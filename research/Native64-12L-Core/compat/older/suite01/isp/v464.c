#include "drivers/media/v4l2-core/v4l2-compat-ioctl32.c"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(sizeof(struct v4l2_event32)),
  (unsigned int)(offsetof(struct v4l2_event32, type)),
  (unsigned int)(offsetof(struct v4l2_event32, u)),
  (unsigned int)(offsetof(struct v4l2_event32, pending)),
  (unsigned int)(offsetof(struct v4l2_event32, sequence)),
  (unsigned int)(offsetof(struct v4l2_event32, timestamp)),
  (unsigned int)(offsetof(struct v4l2_event32, id)),
  (unsigned int)(offsetof(struct v4l2_event32, reserved)),
  (unsigned int)(VIDIOC_DQEVENT32),
};
