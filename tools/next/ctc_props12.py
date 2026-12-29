"""Narrow old QCOM property access to the matching HAL server domains on this board."""
from ctc_source import *
def apply():
    items={
     'hal_bluetooth_qti.te':[('set','hal_bluetooth','vendor_bluetooth_prop')],
     'hal_camera.te':[('set','hal_camera','camera_prop')],
     'hal_display_color.te':[('set','hal_display_color','vendor_qdcmss_prop')],
     'hal_factory_qti_default.te':[('set','vendor_hal_factory_qti','vendor_ctl_vendor_mmid_prop')],
     'hal_gnss_qti.te':[('get','hal_gnss','vendor_pd_locater_dbg_prop')],
     'hal_nfc.te':[('set','hal_nfc','vendor_nfc_nq_prop')],
     'hal_perf_default.te':[('get','hal_perf','vendor_freq_prop')],
     'hal_sensors.te':[('set','hal_sensors','vendor_slpi_prop')],
     'hal_usb_gadget_qti.te':[(action,'hal_usb_gadget','vendor_usb_prop') for action in ('get','set')],
     'wigighalsvc.te':[('set','hal_wigig',prop) for prop in ('vendor_ctl_vendor_wigigsvc_prop','vendor_wigig_prop')]}
    for file,rules in items.items():
        for action,role,prop in rules:
            src='device/qcom/sepolicy-legacy-um/legacy/vendor/common/'+file
            orig='%s_prop(%s, %s)'%(action,role,prop)
            scoped='%s_prop(%s_server, %s)'%(action,role,prop)
            # The broad HAL attributes include framework and app clients. Only the
            # vendor server should access the vendor property. Keep all neverallows.
            quoted=lambda w:chr(96)+w+"'"
            cond='ifelse(ctc_single_slot, '+quoted('true')+', '+quoted(scoped)+', '+quoted(orig)+')'
            replace(src,orig,cond)
    export()
if __name__=='__main__':apply()

