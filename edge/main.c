/* Single-owner NV12 -> H.264 pipeline for the pinned K230 Linux SDK.
 * stdout is private to edge.hd (big endian length followed by Annex B).
 * Based on the SDK smart_ipc buffer lifecycle, Apache-2.0. */
#include <arpa/inet.h>
#include <errno.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <unistd.h>
#include "cam_capture.h"
#include <vcodec.h>

static volatile sig_atomic_t stop;
static void quit(int sig) { (void)sig; stop = 1; }

#define CHECK(call) do { int e = (call); if (e != 0) { \
    fprintf(stderr, "%s failed %d\n", #call, e); goto done; } } while (0)

int main(void) {
    struct cam_capture camera = {.fd = -1};
    kd_enc *enc = NULL;
    kd_bufgroup *input = NULL;
    kd_enc_cfg cfg;
    int rc = 1;
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1) return 1;
    signal(SIGINT, quit);
    signal(SIGTERM, quit);
    signal(SIGPIPE, SIG_IGN);
    CHECK(cam_open(&camera, "/dev/video1", NULL, 1280, 720, V4L2_PIX_FMT_NV12, 4, true));
    if (camera.width != 1280 || camera.height != 720 ||
        camera.frame_size != camera.stride * 720u * 3 / 2) goto done;
    kd_enc_cfg_default(&cfg);
    cfg.codec = KD_CODEC_H264;
    cfg.pixfmt = KD_PIXFMT_NV12;
    cfg.width = camera.width;
    cfg.height = camera.height;
    cfg.stride = camera.stride;
    cfg.framerate = 30;
    cfg.gop = 30;
    cfg.bitrate = 2000000;
    CHECK(kd_enc_create(&enc, &cfg));
    CHECK(kd_bufgroup_create_external(&input, camera.count));
    for (unsigned i=0; i<camera.count; i++)
        CHECK(kd_bufgroup_commit(input, i, camera.bufs[i].dmabuf_fd, camera.frame_size));
    CHECK(kd_enc_attach_input(enc, input));
    CHECK(kd_enc_start(enc));
    CHECK(cam_start(&camera));
    struct pollfd p[2] = {{camera.fd, POLLIN, 0}, {kd_enc_get_fd(enc), POLLIN, 0}};
    while (!stop) {
        int n = poll(p, 2, 2500);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0 || (p[0].revents & (POLLERR | POLLHUP))) goto done;
        unsigned slot;
        if (p[0].revents & POLLIN) {
            int64_t pts;
            int ret = cam_dqbuf(&camera, &slot, &pts);
            if (ret == 0) {
                ret = kd_enc_send_frame(enc, slot, pts);
                if (ret == KD_ERR_AGAIN) CHECK(cam_qbuf(&camera, slot));
                else if (ret != KD_OK) goto done;
            } else if (ret != -EAGAIN) goto done;
        }
        for (;;) {
            kd_packet packet;
            int ret = kd_enc_get_stream(enc, &packet, 0);
            if (ret == KD_ERR_AGAIN) break;
            if (ret != KD_OK) goto done;
            uint32_t size = htonl(packet.size);
            int bad = packet.size && (fwrite(&size, 1, 4, stdout) != 4 ||
                fwrite(packet.data, 1, packet.size, stdout) != packet.size || fflush(stdout));
            CHECK(kd_enc_release_stream(enc, &packet));
            if (bad) goto done;
        }
        while (kd_enc_reclaim_frame(enc, &slot) == KD_OK) CHECK(cam_qbuf(&camera, slot));
    }
    rc = 0;
done:
    if (enc) kd_enc_destroy(enc);
    if (input) kd_bufgroup_destroy(input);
    if (camera.fd >= 0) cam_close(&camera);
    return rc;
}
