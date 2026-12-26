/* fuxi evdev -> uinput touchscreen bridge (ST FTM5 -> standard MT uinput node for OHOS MMI).
 *
 * Finds a direct touchscreen with multitouch ABS_MT_POSITION_X/Y via ioctl capability probes
 * (skipping its own virtual device), grabs it exclusively so OHOS MMI only sees the normalized
 * virtual node, and publishes nodes named "Fuxi Compat Touchscreen" in both /dev/input (outer)
 * and /hmos-root/dev/input (chroot) with uid/gid 6696 (input service).
 *
 * Environment overrides (defaults target 1080x2400 portrait fuxi panel):
 *   FUXI_TOUCH_DEVICE=/dev/input/eventN  force source node
 *   FUXI_TOUCH_OUT_XMAX=<int>           default 1079
 *   FUXI_TOUCH_OUT_YMAX=<int>           default 2399
 *   FUXI_TOUCH_FLIP_Y=1                 invert Y
 *   FUXI_TOUCH_SWAP_XY=1                swap axes
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define MAX_SLOTS 10
#define VIRT_NAME "Fuxi Compat Touchscreen"

static volatile sig_atomic_t running = 1;
static void stop_sig(int sig) { (void)sig; running = 0; }

static void logmsg(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
}

static int test_bit(int bit, const unsigned long *array) {
    const unsigned int nb = (unsigned int)(8 * sizeof(unsigned long));
    return (int)((array[(unsigned)bit / nb] >> ((unsigned)bit % nb)) & 1UL);
}

static int ensure_uinput_node(void) {
    struct stat st;
    if (stat("/dev/uinput", &st) == 0 && S_ISCHR(st.st_mode)) return 0;
    FILE *f = fopen("/sys/class/misc/uinput/dev", "r");
    if (!f) return -1;
    unsigned maj = 0, min = 0;
    int n = fscanf(f, "%u:%u", &maj, &min);
    fclose(f);
    if (n != 2) return -1;
    unlink("/dev/uinput");
    return mknod("/dev/uinput", S_IFCHR | 0660, makedev(maj, min));
}

static int publish_virtual_nodes(void) {
    DIR *dir = opendir("/sys/class/input");
    if (!dir) return -1;
    struct dirent *de;
    int found = 0;
    while ((de = readdir(dir)) != NULL && !found) {
        if (strncmp(de->d_name, "event", 5) != 0 || !de->d_name[5]) continue;
        char path[256], name[128] = {0};
        snprintf(path, sizeof(path), "/sys/class/input/%s/device/name", de->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        if (fgets(name, sizeof(name), f)) name[strcspn(name, "\r\n")] = 0;
        fclose(f);
        if (strcmp(name, VIRT_NAME) != 0) continue;

        snprintf(path, sizeof(path), "/sys/class/input/%s/dev", de->d_name);
        f = fopen(path, "r");
        unsigned maj = 0, min = 0;
        int ok = f && fscanf(f, "%u:%u", &maj, &min) == 2;
        if (f) fclose(f);
        if (!ok) continue;

        const char *dirs[2] = {"/dev/input", "/hmos-root/dev/input"};
        for (int d = 0; d < 2; d++) {
            mkdir(dirs[d], 0755);
            char np[256];
            snprintf(np, sizeof(np), "%s/%s", dirs[d], de->d_name);
            struct stat st;
            if (stat(np, &st) != 0 || !S_ISCHR(st.st_mode) || st.st_rdev != makedev(maj, min)) {
                unlink(np);
                if (mknod(np, S_IFCHR | 0660, makedev(maj, min)) != 0) {
                    logmsg("mknod %s failed: %s", np, strerror(errno));
                    continue;
                }
            }
            chown(np, 6696, 6696);
            chmod(np, 0660);
            logmsg("FUXI_TOUCH_VIRTUAL_NODE_READY path=%s major=%u minor=%u", np, maj, min);
        }
        found = 1;
    }
    closedir(dir);
    return found ? 0 : -1;
}

static int open_touch_device(const char *forced) {
    for (int i = 0; i < 64; i++) {
        char path[64], name[128] = {0};
        if (forced) {
            if (i > 0) break;
            snprintf(path, sizeof(path), "%s", forced);
        } else {
            snprintf(path, sizeof(path), "/dev/input/event%d", i);
        }
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name);
        if (!forced && strcmp(name, VIRT_NAME) == 0) { close(fd); continue; }

        unsigned long evbits[(EV_MAX + 64) / (8 * sizeof(unsigned long))] = {0};
        unsigned long absbits[(ABS_MAX + 64) / (8 * sizeof(unsigned long))] = {0};
        unsigned long propbits[(INPUT_PROP_MAX + 64) / (8 * sizeof(unsigned long))] = {0};
        ioctl(fd, EVIOCGBIT(0, sizeof(evbits)), evbits);
        ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(absbits)), absbits);
        ioctl(fd, EVIOCGPROP(sizeof(propbits)), propbits);
        int mt_x = test_bit(ABS_MT_POSITION_X, absbits);
        int mt_y = test_bit(ABS_MT_POSITION_Y, absbits);
        int direct = test_bit(INPUT_PROP_DIRECT, propbits);
        logmsg("FUXI_TOUCH_SCAN node=%s name='%s' mt_x=%d mt_y=%d direct=%d", path, name, mt_x, mt_y, direct);
        if (mt_x && mt_y && (forced || direct)) {
            ioctl(fd, EVIOCGRAB, 1UL);
            return fd;
        }
        close(fd);
        if (forced) break;
    }
    return -1;
}

static int uinput_setup(int ufd, int xmax, int ymax) {
    if (ioctl(ufd, UI_SET_EVBIT, EV_KEY) < 0 || ioctl(ufd, UI_SET_EVBIT, EV_ABS) < 0) return -1;
    if (ioctl(ufd, UI_SET_KEYBIT, BTN_TOUCH) < 0 || ioctl(ufd, UI_SET_KEYBIT, BTN_TOOL_FINGER) < 0) return -1;

    const int axes[] = {ABS_MT_SLOT, ABS_MT_TRACKING_ID, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_PRESSURE, ABS_MT_TOUCH_MAJOR};
    for (unsigned i = 0; i < sizeof(axes) / sizeof(axes[0]); i++) {
        if (ioctl(ufd, UI_SET_ABSBIT, axes[i]) < 0) return -1;
    }

    struct uinput_setup us;
    memset(&us, 0, sizeof(us));
    us.id.bustype = BUS_VIRTUAL;
    us.id.vendor = 0x1d6b;
    us.id.product = 0x0104;
    us.id.version = 1;
    snprintf(us.name, sizeof(us.name), "%s", VIRT_NAME);
    if (ioctl(ufd, UI_DEV_SETUP, &us) < 0) return -1;

    for (unsigned i = 0; i < sizeof(axes) / sizeof(axes[0]); i++) {
        struct uinput_abs_setup ua;
        memset(&ua, 0, sizeof(ua));
        ua.code = (unsigned short)axes[i];
        switch (axes[i]) {
        case ABS_MT_SLOT: ua.absinfo.minimum = 0; ua.absinfo.maximum = MAX_SLOTS - 1; break;
        case ABS_MT_TRACKING_ID: ua.absinfo.minimum = 0; ua.absinfo.maximum = 65535; break;
        case ABS_MT_POSITION_X: ua.absinfo.minimum = 0; ua.absinfo.maximum = xmax; break;
        case ABS_MT_POSITION_Y: ua.absinfo.minimum = 0; ua.absinfo.maximum = ymax; break;
        case ABS_MT_PRESSURE: ua.absinfo.minimum = 0; ua.absinfo.maximum = 255; break;
        default: ua.absinfo.minimum = 0; ua.absinfo.maximum = 255; break;
        }
        if (ioctl(ufd, UI_ABS_SETUP, &ua) < 0) {
            logmsg("UI_ABS_SETUP code=%d failed: %s", axes[i], strerror(errno));
            return -1;
        }
    }
    return ioctl(ufd, UI_DEV_CREATE);
}

static int emit_ev(int ufd, unsigned short type, unsigned short code, int32_t val) {
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type; ev.code = code; ev.value = val;
    return write(ufd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev) ? 0 : -1;
}

struct slot_state {
    int active;
    int id;
    int raw_x, raw_y;
};

static struct slot_state slots[MAX_SLOTS];
static int g_src_slot = 0;
static int g_next_id = 1;

static int scale_coord(int val, int in_min, int in_max, int out_max) {
    if (in_max <= in_min) return 0;
    long long num = (long long)(val - in_min) * (long long)out_max;
    long long den = (long long)(in_max - in_min);
    long long r = (num + den / 2) / den;
    if (r < 0) r = 0;
    if (r > out_max) r = out_max;
    return (int)r;
}

static int report_uinput(int ufd, int out_xmax, int out_ymax, int ax_min, int ax_max, int ay_min, int ay_max, int flip_y, int swap_xy) {
    int any = 0;
    for (int s = 0; s < MAX_SLOTS; s++) {
        if (emit_ev(ufd, EV_ABS, ABS_MT_SLOT, s) < 0) return -1;
        if (!slots[s].active) {
            if (slots[s].id >= 0) {
                if (emit_ev(ufd, EV_ABS, ABS_MT_TRACKING_ID, -1) < 0) return -1;
                slots[s].id = -1;
            }
            continue;
        }
        any = 1;
        if (slots[s].id < 0) {
            int id = (g_next_id++ % 32000) + 100;
            slots[s].id = id;
            if (emit_ev(ufd, EV_ABS, ABS_MT_TRACKING_ID, id) < 0) return -1;
        }
        int nx, ny;
        if (!swap_xy) {
            nx = scale_coord(slots[s].raw_x, ax_min, ax_max, out_xmax);
            ny = scale_coord(slots[s].raw_y, ay_min, ay_max, out_ymax);
        } else {
            nx = scale_coord(slots[s].raw_y, ay_min, ay_max, out_xmax);
            ny = scale_coord(slots[s].raw_x, ax_min, ax_max, out_ymax);
        }
        if (flip_y) ny = out_ymax - ny;
        if (emit_ev(ufd, EV_ABS, ABS_MT_POSITION_X, nx) < 0) return -1;
        if (emit_ev(ufd, EV_ABS, ABS_MT_POSITION_Y, ny) < 0) return -1;
        if (emit_ev(ufd, EV_ABS, ABS_MT_PRESSURE, 128) < 0) return -1;
        if (emit_ev(ufd, EV_ABS, ABS_MT_TOUCH_MAJOR, 4) < 0) return -1;
    }
    if (emit_ev(ufd, EV_KEY, BTN_TOUCH, any) < 0) return -1;
    if (emit_ev(ufd, EV_KEY, BTN_TOOL_FINGER, any) < 0) return -1;
    if (emit_ev(ufd, EV_SYN, SYN_REPORT, 0) < 0) return -1;
    return 0;
}

int main(int argc, char **argv) {
    const char *forced = getenv("FUXI_TOUCH_DEVICE");
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--device") == 0 && i + 1 < argc) forced = argv[++i];
    }

    setvbuf(stdout, NULL, _IOLBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGTERM, stop_sig);
    signal(SIGINT, stop_sig);

    if (ensure_uinput_node() < 0) {
        logmsg("FUXI_TOUCH_NO_UINPUT: cannot access/mknod /dev/uinput (%s)", strerror(errno));
        return 2;
    }

    const char *env_xmax = getenv("FUXI_TOUCH_OUT_XMAX");
    const char *env_ymax = getenv("FUXI_TOUCH_OUT_YMAX");
    const char *env_fy = getenv("FUXI_TOUCH_FLIP_Y");
    const char *env_sx = getenv("FUXI_TOUCH_SWAP_XY");
    int out_xmax = env_xmax ? atoi(env_xmax) : 1079;
    int out_ymax = env_ymax ? atoi(env_ymax) : 2399;
    int flip_y = env_fy ? atoi(env_fy) : 0;
    int swap_xy = env_sx ? atoi(env_sx) : 0;
    if (out_xmax <= 0) out_xmax = 1079;
    if (out_ymax <= 0) out_ymax = 2399;

    int sfd = open_touch_device(forced);
    if (sfd < 0) { logmsg("FUXI_TOUCH_NO_SOURCE_DEVICE: no direct MT touchscreen found"); return 3; }

    struct input_absinfo ax_info, ay_info;
    memset(&ax_info, 0, sizeof(ax_info));
    memset(&ay_info, 0, sizeof(ay_info));
    if (ioctl(sfd, EVIOCGABS(ABS_MT_POSITION_X), &ax_info) < 0 ||
        ioctl(sfd, EVIOCGABS(ABS_MT_POSITION_Y), &ay_info) < 0) {
        logmsg("EVIOCGABS failed: %s", strerror(errno));
        close(sfd);
        return 4;
    }
    logmsg("FUXI_TOUCH_SRC_AXES x=[%d..%d] y=[%d..%d] out=[0..%d]x[0..%d] flip_y=%d swap_xy=%d",
           ax_info.minimum, ax_info.maximum, ay_info.minimum, ay_info.maximum,
           out_xmax, out_ymax, flip_y, swap_xy);

    int ufd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (ufd < 0 || uinput_setup(ufd, out_xmax, out_ymax) < 0) {
        logmsg("uinput setup failed: %s", strerror(errno));
        if (ufd >= 0) close(ufd);
        close(sfd);
        return 5;
    }
    usleep(150000);
    publish_virtual_nodes();

    logmsg("FUXI_TOUCH_BRIDGE_READY");
    unsigned long frames = 0;
    while (running) {
        struct pollfd pf = {sfd, POLLIN, 0};
        int pr = poll(&pf, 1, 500);
        if (pr < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (pr == 0) continue;

        struct input_event ev[64];
        ssize_t n = read(sfd, ev, sizeof(ev));
        if (n < 0) {
            if (errno == EAGAIN || errno == EINTR) continue;
            break;
        }
        int cnt = (int)(n / (ssize_t)sizeof(struct input_event));
        int touched = 0;
        for (int i = 0; i < cnt; i++) {
            struct input_event *e = &ev[i];
            if (e->type == EV_SYN) {
                if (e->code == SYN_REPORT) touched = 1;
                else if (e->code == SYN_DROPPED) {
                    for (int k = 0; k < MAX_SLOTS; k++) slots[k].active = 0;
                    report_uinput(ufd, out_xmax, out_ymax, ax_info.minimum, ax_info.maximum, ay_info.minimum, ay_info.maximum, flip_y, swap_xy);
                }
                continue;
            }
            if (e->type != EV_ABS) continue;
            if (e->code == ABS_MT_SLOT) {
                if (e->value >= 0 && e->value < MAX_SLOTS) g_src_slot = e->value;
            } else if (e->code == ABS_MT_TRACKING_ID) {
                slots[g_src_slot].active = e->value >= 0;
            } else if (e->code == ABS_MT_POSITION_X) {
                slots[g_src_slot].raw_x = e->value;
            } else if (e->code == ABS_MT_POSITION_Y) {
                slots[g_src_slot].raw_y = e->value;
            }
        }
        if (touched) {
            if (report_uinput(ufd, out_xmax, out_ymax, ax_info.minimum, ax_info.maximum, ay_info.minimum, ay_info.maximum, flip_y, swap_xy) < 0) break;
            frames++;
            if (frames == 1 || (frames % 2000) == 0) logmsg("FUXI_TOUCH_ALIVE frames=%lu", frames);
        }
    }

    ioctl(sfd, EVIOCGRAB, 0UL);
    close(sfd);
    for (int k = 0; k < MAX_SLOTS; k++) slots[k].active = 0;
    report_uinput(ufd, out_xmax, out_ymax, ax_info.minimum, ax_info.maximum, ay_info.minimum, ay_info.maximum, flip_y, swap_xy);
    ioctl(ufd, UI_DEV_DESTROY);
    close(ufd);
    logmsg("FUXI_TOUCH_BRIDGE_END frames=%lu", frames);
    return 0;
}
