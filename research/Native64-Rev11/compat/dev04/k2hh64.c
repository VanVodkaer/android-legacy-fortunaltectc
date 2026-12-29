#include "drivers/sensors/k2hh.c"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(EV_REL),
  (unsigned int)(REL_X),
  (unsigned int)(REL_Y),
  (unsigned int)(REL_Z),
  (unsigned int)(REL_DIAL),
  (unsigned int)(REL_MISC),
  (unsigned int)(SYN_REPORT),
};
