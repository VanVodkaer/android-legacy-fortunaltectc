// SPDX-License-Identifier: GPL-2.0-only
/*
 * Experimental SM-G5309W Rev11 Innolux HX8389C, firmware ID INH_534490.
 * Derived from the Rev11 downstream DT and its working 3.10 panel settings.
 * Protocol tests use a recorder only. Electrical behavior remains untested.
 */
#include <linux/backlight.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/irqflags.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/regulator/consumer.h>

#include <drm/drm_connector.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>
#include <drm/drm_probe_helper.h>
#include "ctc-steps.h"

struct ctc_panel {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct regulator *vddio;
	struct gpio_desc *reset, *lcd, *bl;
	struct mutex lock;
	bool active;
};

static const struct drm_display_mode ctc_mode = {
	.clock = 574 * 976 * 60 / 1000,
	.hdisplay = 540,
	.hsync_start = 540 + 10,
	.hsync_end = 540 + 10 + 14,
	.htotal = 540 + 10 + 14 + 10,
	.vdisplay = 960,
	.vsync_start = 960 + 9,
	.vsync_end = 960 + 9 + 2,
	.vtotal = 960 + 9 + 2 + 5,
	.width_mm = 62,
	.height_mm = 110,
};

static int ctc_send(void *ctx, const struct ctc_step *step, int lp)
{
	struct ctc_panel *ctc = ctx;
	struct mipi_dsi_host *host = ctc->dsi->host;
	struct mipi_dsi_msg msg = {
		.channel = ctc->dsi->channel,
		.type = step->type,
		.flags = lp ? MIPI_DSI_MSG_USE_LPM : 0,
		.tx_len = step->len,
		.tx_buf = step->payload,
	};
	ssize_t sent;

	/* A helper picking the type by length alone would send 0x15 for
	 * multiple commands which must preserve the Samsung 0x39 packet. */
	if (!host || !host->ops || !host->ops->transfer)
		return -EOPNOTSUPP;
	sent = host->ops->transfer(host, &msg);
	if (sent < 0)
		return sent;
	return sent < step->len ? -EIO : 0;
}

static void ctc_wait(void *ctx, unsigned int ms)
{
	fsleep(ms * 1000);
}

static int ctc_update(struct backlight_device *bl)
{
	struct ctc_panel *ctc = bl_get_data(bl);
	int level = backlight_get_brightness(bl);
	int ret = 0;

	mutex_lock(&ctc->lock);
	if (ctc->active) {
		ret = ctc_luminance(ctc, clamp(level, 0, 255), ctc_send);
		if (!ret)
			usleep_range(1000, 1500);
	}
	mutex_unlock(&ctc->lock);
	return ret;
}

static const struct backlight_ops ctc_bl_ops = {
	.update_status = ctc_update,
};

/* The TLMM pin used by the original KTD3102 is non-sleeping. */
static void ctc_set_current(struct ctc_panel *ctc)
{
	unsigned long flags;
	int i;

	local_irq_save(flags);
	for (i = 0; i < 5; i++) {
		gpiod_set_value(ctc->bl, 0);
		udelay(3);
		gpiod_set_value(ctc->bl, 1);
		udelay(3);
	}
	local_irq_restore(flags);
	usleep_range(1000, 1500);
}

static int ctc_power_down(struct ctc_panel *ctc)
{
	gpiod_set_value(ctc->bl, 0);
	gpiod_set_value_cansleep(ctc->reset, 1);
	usleep_range(200, 400);
	gpiod_set_value_cansleep(ctc->lcd, 0);
	usleep_range(200, 400);
	return regulator_disable(ctc->vddio);
}

static int ctc_prepare(struct drm_panel *panel)
{
	struct ctc_panel *ctc = container_of(panel, struct ctc_panel, panel);
	int ret;

	mutex_lock(&ctc->lock);
	if (ctc->active) {
		ret = 0;
		goto out;
	}
	ret = regulator_enable(ctc->vddio);
	if (ret < 0)
		goto out;
	gpiod_set_value_cansleep(ctc->lcd, 1);
	usleep_range(100, 250);
	/* GPIO 25 is active low. Physical sequence is high, low, high. */
	gpiod_set_value_cansleep(ctc->reset, 0);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctc->reset, 1);
	usleep_range(2000, 2500);
	gpiod_set_value_cansleep(ctc->reset, 0);
	msleep(80);
	ret = ctc_sequence(ctc, 1, ctc_send, ctc_wait);
	if (ret < 0) {
		ctc_power_down(ctc);
		goto out;
	}
	ctc_set_current(ctc);
	ctc->active = true;
out:
	mutex_unlock(&ctc->lock);
	return ret;
}

static int ctc_unprepare(struct drm_panel *panel)
{
	struct ctc_panel *ctc = container_of(panel, struct ctc_panel, panel);
	int ret = 0;

	mutex_lock(&ctc->lock);
	if (ctc->active) {
		ctc->active = false;
		if (ctc_sequence(ctc, 0, ctc_send, ctc_wait) < 0)
			dev_warn(panel->dev, "Panel did not acknowledge sleep\n");
		ret = ctc_power_down(ctc);
	}
	mutex_unlock(&ctc->lock);
	return ret;
}

static int ctc_get_modes(struct drm_panel *panel, struct drm_connector *connector)
{
	return drm_connector_helper_get_modes_fixed(connector, &ctc_mode);
}

static const struct drm_panel_funcs ctc_funcs = {
	.prepare = ctc_prepare,
	.unprepare = ctc_unprepare,
	.get_modes = ctc_get_modes,
};

static int ctc_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct ctc_panel *ctc;
	const struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.brightness = 96,
		.max_brightness = 255,
	};
	int ret;

	ctc = devm_drm_panel_alloc(dev, struct ctc_panel, panel, &ctc_funcs,
				   DRM_MODE_CONNECTOR_DSI);
	if (IS_ERR(ctc))
		return PTR_ERR(ctc);
	mutex_init(&ctc->lock);
	ctc->dsi = dsi;
	ctc->vddio = devm_regulator_get(dev, "vddio");
	if (IS_ERR(ctc->vddio))
		return dev_err_probe(dev, PTR_ERR(ctc->vddio), "VDDIO unavailable\n");
	ctc->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ctc->reset))
		return dev_err_probe(dev, PTR_ERR(ctc->reset), "No reset line\n");
	ctc->lcd = devm_gpiod_get(dev, "enable", GPIOD_OUT_LOW);
	if (IS_ERR(ctc->lcd))
		return dev_err_probe(dev, PTR_ERR(ctc->lcd), "No LCD enable line\n");
	ctc->bl = devm_gpiod_get(dev, "backlight-enable", GPIOD_OUT_LOW);
	if (IS_ERR(ctc->bl))
		return dev_err_probe(dev, PTR_ERR(ctc->bl), "No backlight line\n");
	if (gpiod_cansleep(ctc->bl))
		return dev_err_probe(dev, -EINVAL, "Backlight needs TLMM GPIO\n");

	ctc->panel.backlight = devm_backlight_device_register(dev, dev_name(dev),
					dev, ctc, &ctc_bl_ops, &props);
	if (IS_ERR(ctc->panel.backlight))
		return PTR_ERR(ctc->panel.backlight);
	ctc->panel.prepare_prev_first = true;
	mipi_dsi_set_drvdata(dsi, ctc);
	dsi->lanes = 2;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_SYNC_PULSE |
			  MIPI_DSI_MODE_NO_EOT_PACKET;
	drm_panel_add(&ctc->panel);
	ret = mipi_dsi_attach(dsi);
	if (ret < 0)
		drm_panel_remove(&ctc->panel);
	return ret;
}

static void ctc_remove(struct mipi_dsi_device *dsi)
{
	struct ctc_panel *ctc = mipi_dsi_get_drvdata(dsi);

	drm_panel_disable(&ctc->panel);
	drm_panel_unprepare(&ctc->panel);
	mipi_dsi_detach(dsi);
	drm_panel_remove(&ctc->panel);
}

static const struct of_device_id ctc_match[] = {
	{ .compatible = "samsung,fortunaltectc-hx8389c" },
	{}
};
MODULE_DEVICE_TABLE(of, ctc_match);

static struct mipi_dsi_driver ctc_driver = {
	.probe = ctc_probe,
	.remove = ctc_remove,
	.driver = {
		.name = "panel-samsung-ctc-rev11",
		.of_match_table = ctc_match,
	},
};
module_mipi_dsi_driver(ctc_driver);
MODULE_DESCRIPTION("SM-G5309W CTC revision 11 QHD panel (experimental)");
MODULE_LICENSE("GPL");

