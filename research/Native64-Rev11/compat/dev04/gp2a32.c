#include "drivers/sensors/gp2a002.c"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(EV_ABS),
  (unsigned int)(ABS_DISTANCE),
  (unsigned int)(SYN_REPORT),
};
