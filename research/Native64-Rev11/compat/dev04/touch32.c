#include "drivers/input/touchscreen/zinitix/zinitix_bt541_ts.c"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(EV_ABS),
  (unsigned int)(SYN_REPORT),
  (unsigned int)(BTN_TOUCH),
  (unsigned int)(ABS_MT_POSITION_X),
  (unsigned int)(ABS_MT_POSITION_Y),
  (unsigned int)(ABS_MT_TRACKING_ID),
  (unsigned int)(ABS_MT_WIDTH_MAJOR),
  (unsigned int)(ABS_MT_WIDTH_MINOR),
  (unsigned int)(ABS_MT_PRESSURE),
  (unsigned int)(ABS_MT_TOUCH_MAJOR),
  (unsigned int)(ABS_MT_TOUCH_MINOR),
  (unsigned int)(TOUCH_POINT_MODE),
  (unsigned int)(KEY_BACK),
};
