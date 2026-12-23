// SPDX-License-Identifier: GPL-2.0
/*
 * p102gen2kr.c — kretprobe on nvidia.ko's nv_pci_probe to push all P102-100
 * PCIe links from Gen1 to Gen2 (KODAMA P102 recipe, kernel ioremap/writel path).
 */
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/kprobes.h>
#include <linux/pci.h>
#include <linux/pci_regs.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/workqueue.h>
#include <linux/fs.h>
#include <linux/file.h>
#include <linux/mutex.h>

#define NV_VENDOR   0x10de
#define NV_DEV_P102 0x1b07
#define MAX_DEVICES 8

#define OFF_CAP2       0x880A4   /* LINK_CAP2 mirror (read-only) */
#define OFF_PTOP_FS4   0x2241C   /* PTOP_FS4 live capability gates */
#define OFF_PRIV_MISC1 0x8841C   /* PRIV_MISC_1: bits[14:13] GEN2_DIS */
#define OFF_CYA        0x8C2C0   /* CYA_0: bit2 DIS_G2 */
#define OFF_CYA1       0x8C300   /* CYA_1: bit4 */
#define OFF_LINKCFG0   0x8C040   /* LINK_CONFIG_0: SPEED[19:18], 1=5GT/s */
#define OFF_LCTRL2     0x8C1C0   /* LCTRL_2: [19:16] link rate, 2=Gen2 */
#define OFF_VSEC       0x88610   /* VSEC_HIERARCHY */
#define OFF_LTSSM      0x8872C   /* XVE_OVR: write 6 to trigger LTSSM */
#define BAR0_LEN       0x90000

struct recipe_ent {
    u32 off, mask, val;
    const char *name;
};

static const struct recipe_ent recipe[] = {
    { OFF_LTSSM,       0xF,       6,            "0x8872C" },
    { OFF_PTOP_FS4,    0x81,      0x81,         "0x2241C" },
    { OFF_PRIV_MISC1,  0x6000,    0,            "0x8841C" },
    { OFF_CYA,         0x4,       0,            "0x8C2C0" },
    { OFF_CYA1,        0x10,      0,            "0x8C300" },
    { OFF_LINKCFG0,    0xC0000,   0x40000,      "0x8C040" },
    { OFF_LCTRL2,      0xF0000,   0x20000,      "0x8C1C0" },
    { OFF_VSEC,        0x1001,    1,            "0x88610" },
};

static int guard_rounds;
module_param(guard_rounds, int, 0644);
static int retrain_min_ms = 2000;
module_param(retrain_min_ms, int, 0644);
static int stage_gap_ms = 150;
module_param(stage_gap_ms, int, 0644);
static int debounce_cnt = 3;
module_param(debounce_cnt, int, 0644);
static int guard_period_ms = 200;
module_param(guard_period_ms, int, 0644);
static int speed_settle_ms = 800;
module_param(speed_settle_ms, int, 0644);
static int allow_busy_retrain = 1;
module_param(allow_busy_retrain, int, 0644);
static bool guard_enabled = true;
module_param(guard_enabled, bool, 0644);

struct p102_dev {
    int domain;
    unsigned int bus;
    unsigned int devfn;
    void __iomem *early_bar;
    int guard_left;
    int pushback_cnt, retrain_cnt;
    int retrain_stage, low_streak;
    bool bad_read_logged;
    unsigned long last_retrain_jiffies, last_speed_fix_jiffies;
    unsigned long stage_start_jiffies, last_attempt_jiffies;
};

static struct p102_dev devs[MAX_DEVICES];
static int n_devs;
static DEFINE_MUTEX(p102_lock);

static struct kretprobe krp;
static struct delayed_work gen2_work;
static void push_fn(struct work_struct *w);
static struct work_struct push_work;
static int nvidia_ref_baseline = -1;

static void bdf_str(const struct p102_dev *d, char *buf, size_t len)
{
    snprintf(buf, len, "%04x:%02x:%02x.%u",
             d->domain, d->bus, d->devfn >> 3, d->devfn & 7);
}

static struct pci_dev *get_dev(int i)
{
    return pci_get_domain_bus_and_slot(devs[i].domain, devs[i].bus,
                                       devs[i].devfn);
}

static int read_nvidia_refcnt(void)
{
    struct file *f;
    char buf[16] = {0};
    loff_t pos = 0;
    ssize_t n;
    int val;

    f = filp_open("/sys/module/nvidia/refcnt", O_RDONLY, 0);
    if (IS_ERR(f))
        return -1;
    n = kernel_read(f, buf, sizeof(buf) - 1, &pos);
    filp_close(f, NULL);
    if (n <= 0)
        return -1;
    if (kstrtoint(buf, 10, &val))
        return -1;
    return val;
}

static bool gpu_busy(void)
{
    int refs = read_nvidia_refcnt();

    if (refs < 0)
        return true;
    if (nvidia_ref_baseline < 0) {
        nvidia_ref_baseline = refs;
        return false;
    }
    return refs > nvidia_ref_baseline;
}

static bool ok_readl(void __iomem *bar, u32 off, u32 *out)
{
    u32 v = readl(bar + off);

    if (v == 0xFFFFFFFFu || (v >> 16) == 0xBADF)
        return false;
    *out = v;
    return true;
}

static bool write_speed_gen2(void __iomem *bar, bool verify)
{
    u32 lk, nv, rb;

    if (!ok_readl(bar, OFF_LINKCFG0, &lk)) {
        pr_warn("p102gen2kr: LINKCFG0 unreadable, skip speed write\n");
        return false;
    }
    if ((lk & 1u) != 0) {
        pr_warn("p102gen2kr: LINKCFG0=%08x has COMMIT bit, refuse\n", lk);
        return false;
    }
    /* keep bit29=1, bit31=0 (both-zero or both-one drops the card) */
    if ((lk & (1u << 29)) == 0 || (lk & (1u << 31)) != 0) {
        pr_warn("p102gen2kr: LINKCFG0=%08x unsafe high bits, refuse\n", lk);
        return false;
    }
    nv = (lk & ~0x000C0000u) | (1u << 18);
    if (nv == lk)
        return true;
    writel(nv, bar + OFF_LINKCFG0);
    if (!verify)
        return true;
    msleep(20);
    if (!ok_readl(bar, OFF_LINKCFG0, &rb) || (rb & 0x000C0000u) != (1u << 18)) {
        pr_err("p102gen2kr: speed write did not latch (rb=%08x)\n", rb);
        return false;
    }
    return true;
}

static bool apply_recipe(void __iomem *bar)
{
    int i;

    for (i = 0; i < ARRAY_SIZE(recipe); i++) {
        const struct recipe_ent *e = &recipe[i];
        u32 old, nv, rb;

        if (e->off == OFF_LINKCFG0) {
            if (!write_speed_gen2(bar, true))
                return false;
            continue;
        }
        if (!ok_readl(bar, e->off, &old)) {
            pr_err("p102gen2kr: read %s failed\n", e->name);
            return false;
        }
        nv = (old & ~e->mask) | (e->val & e->mask);
        if (nv == old)
            continue;
        writel(nv, bar + e->off);
        msleep(20);
        if (!ok_readl(bar, e->off, &rb) || (rb & e->mask) != (e->val & e->mask)) {
            pr_err("p102gen2kr: %s write failed (%08x -> %08x, rb=%08x)\n",
                   e->name, old, nv, rb);
            return false;
        }
    }
    return true;
}

static void set_tls_both(struct pci_dev *gpu, struct pci_dev *up, const char *bdf)
{
    u16 ctl2;

    if (!pcie_capability_read_word(gpu, PCI_EXP_LNKCTL2, &ctl2) &&
        (ctl2 & PCI_EXP_LNKCTL2_TLS) != PCI_EXP_LNKCTL2_TLS_5_0GT) {
        pcie_capability_write_word(gpu, PCI_EXP_LNKCTL2,
            (ctl2 & ~PCI_EXP_LNKCTL2_TLS) | PCI_EXP_LNKCTL2_TLS_5_0GT);
        pr_info("p102gen2kr: %s ep LNKCTL2 %04x -> 2\n", bdf, ctl2);
    }
    if (up && !pcie_capability_read_word(up, PCI_EXP_LNKCTL2, &ctl2) &&
        (ctl2 & PCI_EXP_LNKCTL2_TLS) != PCI_EXP_LNKCTL2_TLS_5_0GT) {
        pcie_capability_write_word(up, PCI_EXP_LNKCTL2,
            (ctl2 & ~PCI_EXP_LNKCTL2_TLS) | PCI_EXP_LNKCTL2_TLS_5_0GT);
        pr_info("p102gen2kr: %s root LNKCTL2 %04x -> 2\n", bdf, ctl2);
    }
}

static void retrain_root(struct pci_dev *up, const char *bdf)
{
    u16 ctl;

    if (up && !pcie_capability_read_word(up, PCI_EXP_LNKCTL, &ctl)) {
        pcie_capability_write_word(up, PCI_EXP_LNKCTL, ctl | PCI_EXP_LNKCTL_RL);
        pr_info("p102gen2kr: %s root LNKCTL %04x -> %04x (Retrain)\n",
                bdf, ctl, ctl | PCI_EXP_LNKCTL_RL);
    }
}

static void discover_devs(void)
{
    struct pci_dev *p = NULL;

    n_devs = 0;
    while ((p = pci_get_device(NV_VENDOR, NV_DEV_P102, p))) {
        struct p102_dev *d;

        if (n_devs >= MAX_DEVICES) {
            pr_warn("p102gen2kr: more than %d P102 devices, ignoring rest\n",
                    MAX_DEVICES);
            pci_dev_put(p);
            break;
        }
        d = &devs[n_devs];
        memset(d, 0, sizeof(*d));
        d->domain = pci_domain_nr(p->bus);
        d->bus = p->bus->number;
        d->devfn = p->devfn;
        d->early_bar = ioremap(pci_resource_start(p, 0), BAR0_LEN);
        pr_info("p102gen2kr: found P102 %04x:%02x:%02x.%u BAR0 @ %llx -> %px\n",
                d->domain, d->bus, d->devfn >> 3, d->devfn & 7,
                (unsigned long long)pci_resource_start(p, 0), d->early_bar);
        n_devs++;
    }
    pr_info("p102gen2kr: %d P102 device(s) discovered\n", n_devs);
}

static void push_one(int idx)
{
    struct p102_dev *d = &devs[idx];
    struct pci_dev *gpu, *up = NULL;
    void __iomem *bar;
    char bdf[24];
    u16 sta = 0;
    u32 cap2 = 0;
    int i;

    bdf_str(d, bdf, sizeof(bdf));
    gpu = get_dev(idx);
    if (!gpu) {
        pr_warn("p102gen2kr: %s gone, skip push\n", bdf);
        return;
    }
    if (!gpu->driver) {
        pr_info("p102gen2kr: %s not bound to driver yet, skip push\n", bdf);
        goto put;
    }
    bar = ioremap(pci_resource_start(gpu, 0), BAR0_LEN);
    if (!bar) {
        pr_err("p102gen2kr: %s ioremap failed\n", bdf);
        goto put;
    }
    pr_info("p102gen2kr: [%s] start cap2=%08x 2241c=%08x 8841c=%08x 8c040=%08x 8c1c0=%08x 88610=%08x\n",
            bdf, readl(bar + OFF_CAP2), readl(bar + OFF_PTOP_FS4),
            readl(bar + OFF_PRIV_MISC1), readl(bar + OFF_LINKCFG0),
            readl(bar + OFF_LCTRL2), readl(bar + OFF_VSEC));

    if (!apply_recipe(bar)) {
        pr_err("p102gen2kr: %s recipe failed\n", bdf);
        iounmap(bar);
        goto put;
    }
    for (i = 0; i < 40; i++) {
        cap2 = readl(bar + OFF_CAP2);
        if ((cap2 & 0x6) == 0x6)
            break;
        msleep(50);
    }
    pr_info("p102gen2kr: [%s] after recipe cap2=%08x 8c040=%08x (%dms)\n",
            bdf, cap2, readl(bar + OFF_LINKCFG0), i * 50);
    iounmap(bar);
    msleep(50);

    up = pci_upstream_bridge(gpu);
    set_tls_both(gpu, up, bdf);
    retrain_root(up, bdf);

    for (i = 0; i < 20; i++) {
        msleep(100);
        if (pcie_capability_read_word(gpu, PCI_EXP_LNKSTA, &sta))
            continue;
        if ((sta & PCI_EXP_LNKSTA_CLS) >= PCI_EXP_LNKSTA_CLS_5_0GB) {
            pr_info("p102gen2kr: %s SUCCESS Gen%u LNKSTA=%04x\n",
                    bdf, sta & PCI_EXP_LNKSTA_CLS, sta);
            break;
        }
    }
    if (i == 20)
        pr_warn("p102gen2kr: %s not Gen2, LNKSTA=%04x\n", bdf, sta);

    d->last_retrain_jiffies = jiffies;
    d->last_attempt_jiffies = jiffies;
    d->stage_start_jiffies = jiffies;
    d->retrain_stage = 0;
    d->low_streak = 0;
    d->bad_read_logged = false;
    d->guard_left = (guard_rounds > 0) ? guard_rounds : 1;

put:
    if (up)
        pci_dev_put(up);
    pci_dev_put(gpu);
}

static void push_fn(struct work_struct *w)
{
    int i;

    mutex_lock(&p102_lock);
    for (i = 0; i < n_devs; i++)
        push_one(i);
    schedule_delayed_work(&gen2_work, msecs_to_jiffies(100));
    mutex_unlock(&p102_lock);
}

static void guard_one(int idx)
{
    struct p102_dev *d = &devs[idx];
    struct pci_dev *gpu, *up;
    void __iomem *bar;
    char bdf[24];
    u32 v, lk;
    u16 st = 0;

    bdf_str(d, bdf, sizeof(bdf));
    gpu = get_dev(idx);
    if (!gpu)
        return;
    if (!gpu->driver)
        goto put;

    bar = ioremap(pci_resource_start(gpu, 0), BAR0_LEN);
    if (!bar)
        goto put;

    if (!ok_readl(bar, OFF_CAP2, &v))
        goto unmap;
    if (!ok_readl(bar, OFF_LINKCFG0, &lk)) {
        if (!d->bad_read_logged) {
            pr_warn("p102gen2kr: %s guard LINKCFG0 unreadable, skip\n", bdf);
            d->bad_read_logged = true;
        }
        goto unmap;
    }
    d->bad_read_logged = false;
    if ((lk & 1u) != 0) {
        pr_warn_ratelimited("p102gen2kr: %s guard COMMIT=1, refuse\n", bdf);
        goto unmap;
    }
    if (((lk >> 18) & 0x3) != 1) {
        if ((lk & (1u << 29)) && !(lk & (1u << 31))) {
            writel((lk & ~0x000C0000u) | (1u << 18), bar + OFF_LINKCFG0);
            d->last_speed_fix_jiffies = jiffies;
            d->pushback_cnt++;
            pr_info_ratelimited("p102gen2kr: %s guard speed back to 1 (#%d)\n",
                                bdf, d->pushback_cnt);
        }
    }
    if (pcie_capability_read_word(gpu, PCI_EXP_LNKSTA, &st))
        goto unmap;
    if ((st & PCI_EXP_LNKSTA_CLS) >= PCI_EXP_LNKSTA_CLS_5_0GB) {
        d->low_streak = 0;
        d->retrain_stage = 0;
        goto unmap;
    }
    d->low_streak++;
    if (!guard_enabled)
        goto unmap;
    if (d->retrain_stage == 1) {
        if (time_before(jiffies, d->stage_start_jiffies +
                        msecs_to_jiffies(stage_gap_ms)))
            goto unmap;
        up = pci_upstream_bridge(gpu);
        retrain_root(up, bdf);
        if (up)
            pci_dev_put(up);
        d->retrain_stage = 0;
        d->low_streak = 0;
        goto unmap;
    }
    if (d->low_streak < debounce_cnt)
        goto unmap;
    if (time_before(jiffies, d->last_attempt_jiffies +
                    msecs_to_jiffies(retrain_min_ms)))
        goto unmap;
    if (time_before(jiffies, d->last_speed_fix_jiffies +
                    msecs_to_jiffies(speed_settle_ms)))
        goto unmap;
    if (!allow_busy_retrain && gpu_busy())
        goto unmap;
    up = pci_upstream_bridge(gpu);
    set_tls_both(gpu, up, bdf);
    if (up)
        pci_dev_put(up);
    writel(0x00000006, bar + OFF_LTSSM);
    d->retrain_stage = 1;
    d->stage_start_jiffies = jiffies;
    d->last_attempt_jiffies = jiffies;
    d->last_retrain_jiffies = jiffies;
    d->low_streak = 0;
    d->retrain_cnt++;
    pr_info("p102gen2kr: %s guard trigger training 0x8872C=6 (#%d, LNKSTA=%04x)\n",
            bdf, d->retrain_cnt, st);
unmap:
    iounmap(bar);
put:
    pci_dev_put(gpu);
}

static void guard_fn(struct work_struct *w)
{
    bool active = false;
    int i;

    mutex_lock(&p102_lock);
    for (i = 0; i < n_devs; i++) {
        struct p102_dev *d = &devs[i];
        bool last = false;
        char bdf[24];

        if (guard_rounds > 0) {
            if (d->guard_left <= 0)
                continue;
            last = (d->guard_left == 1);
        }
        guard_one(i);
        if (guard_rounds > 0) {
            d->guard_left--;
            if (last) {
                bdf_str(d, bdf, sizeof(bdf));
                pr_info("p102gen2kr: %s guard finished, speed fixes %d, retrains %d\n",
                        bdf, d->pushback_cnt, d->retrain_cnt);
                d->guard_left = -1; /* suppress "finished" repeats */
            } else {
                active = true;
            }
        } else {
            active = true;
        }
    }
    if (active)
        schedule_delayed_work(&gen2_work, msecs_to_jiffies(guard_period_ms));
    mutex_unlock(&p102_lock);
}

static void fast_path_all(void)
{
    int i;

    for (i = 0; i < n_devs; i++) {
        struct p102_dev *d = &devs[i];
        struct pci_dev *gpu;
        char bdf[24];
        u32 lk;

        if (!d->early_bar)
            continue;
        gpu = get_dev(i);
        bdf_str(d, bdf, sizeof(bdf));
        if (!gpu || !gpu->driver) {
            pr_info("p102gen2kr: %s not bound during probe, skip fast path\n", bdf);
            if (gpu)
                pci_dev_put(gpu);
            continue;
        }
        pci_dev_put(gpu);
        lk = readl(d->early_bar + OFF_LINKCFG0);
        if (lk != 0xFFFFFFFFu && (lk & 1u) == 0 &&
            (lk & (1u << 29)) && !(lk & (1u << 31))) {
            writel((lk & ~0x000C0000u) | (1u << 18), d->early_bar + OFF_LINKCFG0);
            writel(0x00000006, d->early_bar + OFF_LTSSM);
            pr_info("p102gen2kr: %s fast SPEED=1 + LTSSM=6 (was %08x)\n", bdf, lk);
        } else {
            pr_warn("p102gen2kr: %s fast path unsafe LINKCFG0=%08x, skip\n",
                    bdf, lk);
        }
    }
}

static int ret_handler(struct kretprobe_instance *ri, struct pt_regs *regs)
{
    fast_path_all();
    schedule_work(&push_work);
    pr_info("p102gen2kr: nv_pci_probe returned, push queued (%d cards)\n", n_devs);
    return 0;
}

static int __init p102gen2kr_init(void)
{
    int ret, rc, i;

    memset(&krp, 0, sizeof(krp));
    krp.kp.symbol_name = "nv_pci_probe";
    krp.handler = ret_handler;
    krp.maxactive = 8;

    INIT_DELAYED_WORK(&gen2_work, guard_fn);
    INIT_WORK(&push_work, push_fn);

    rc = read_nvidia_refcnt();
    if (rc >= 0) {
        nvidia_ref_baseline = rc;
        pr_info("p102gen2kr: nvidia refcnt baseline = %d\n", rc);
    }

    discover_devs();

    ret = register_kretprobe(&krp);
    if (ret) {
        pr_err("p102gen2kr: register_kretprobe failed %d\n", ret);
        for (i = 0; i < n_devs; i++) {
            if (devs[i].early_bar) {
                iounmap(devs[i].early_bar);
                devs[i].early_bar = NULL;
            }
        }
        return ret;
    }
    pr_info("p102gen2kr: kretprobe on nv_pci_probe registered\n");
    return 0;
}

static void __exit p102gen2kr_exit(void)
{
    int i;

    unregister_kretprobe(&krp);
    cancel_work_sync(&push_work);
    cancel_delayed_work_sync(&gen2_work);
    for (i = 0; i < n_devs; i++) {
        if (devs[i].early_bar) {
            iounmap(devs[i].early_bar);
            devs[i].early_bar = NULL;
        }
    }
    pr_info("p102gen2kr: unloaded\n");
}

module_init(p102gen2kr_init);
module_exit(p102gen2kr_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Push NVIDIA P102-100 PCIe links to Gen2 after nv_pci_probe");
