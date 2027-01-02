#define ACE5_PRIVATE_IMPLEMENTATION
#include "private_api.h"
#include <linux/module.h>
#include "sheng_hmos_api_v1.h"
#include <linux/delay.h>
#include <linux/moduleparam.h>
#include <linux/string.h>

/* Runtime fallback for kernels that do not build the sheng_hmos_exports overlay in.
 * The Stage-1 probe runs as root with kptr_restrict=0 and reads the 20 function
 * addresses from /proc/kallsyms, then passes them as module parameters (a0..a19)
 * through finit_module().  The kernel's own __symbol_get() path is still tried
 * first so kernels with the compiled-in exports overlay keep their existing
 * behaviour. */
static unsigned long long sh_runtime_addr[20];
#define SH_RUNTIME_PARAM(i) module_param_named(a##i, sh_runtime_addr[i], ullong, 0)
SH_RUNTIME_PARAM(0);  SH_RUNTIME_PARAM(1);  SH_RUNTIME_PARAM(2);  SH_RUNTIME_PARAM(3);
SH_RUNTIME_PARAM(4);  SH_RUNTIME_PARAM(5);  SH_RUNTIME_PARAM(6);  SH_RUNTIME_PARAM(7);
SH_RUNTIME_PARAM(8);  SH_RUNTIME_PARAM(9);  SH_RUNTIME_PARAM(10); SH_RUNTIME_PARAM(11);
SH_RUNTIME_PARAM(12); SH_RUNTIME_PARAM(13); SH_RUNTIME_PARAM(14); SH_RUNTIME_PARAM(15);
SH_RUNTIME_PARAM(16); SH_RUNTIME_PARAM(17); SH_RUNTIME_PARAM(18); SH_RUNTIME_PARAM(19);

static struct sheng_hmos_ipc_api_v1 sh_runtime_api;
static const struct sheng_hmos_ipc_api_v1 *sh_runtime_api_get(void)
{
    int i;
    for (i = 0; i < 20; i++)
        if (!sh_runtime_addr[i])
            return NULL;
    memset(&sh_runtime_api, 0, sizeof(sh_runtime_api));
    sh_runtime_api.magic = SHENG_HMOS_API_MAGIC;
    sh_runtime_api.version = 1;
    sh_runtime_api.size = sizeof(sh_runtime_api);
    sh_runtime_api.api___list_lru_init = (typeof(sh_runtime_api.api___list_lru_init))(unsigned long)sh_runtime_addr[0];
    sh_runtime_api.api___wake_up_pollfree = (typeof(sh_runtime_api.api___wake_up_pollfree))(unsigned long)sh_runtime_addr[1];
    sh_runtime_api.api_close_fd_get_file = (typeof(sh_runtime_api.api_close_fd_get_file))(unsigned long)sh_runtime_addr[2];
    sh_runtime_api.api_has_capability_noaudit = (typeof(sh_runtime_api.api_has_capability_noaudit))(unsigned long)sh_runtime_addr[3];
    sh_runtime_api.api_list_lru_add = (typeof(sh_runtime_api.api_list_lru_add))(unsigned long)sh_runtime_addr[4];
    sh_runtime_api.api_list_lru_count_node = (typeof(sh_runtime_api.api_list_lru_count_node))(unsigned long)sh_runtime_addr[5];
    sh_runtime_api.api_list_lru_del = (typeof(sh_runtime_api.api_list_lru_del))(unsigned long)sh_runtime_addr[6];
    sh_runtime_api.api_list_lru_destroy = (typeof(sh_runtime_api.api_list_lru_destroy))(unsigned long)sh_runtime_addr[7];
    sh_runtime_api.api_list_lru_isolate = (typeof(sh_runtime_api.api_list_lru_isolate))(unsigned long)sh_runtime_addr[8];
    sh_runtime_api.api_list_lru_walk_node = (typeof(sh_runtime_api.api_list_lru_walk_node))(unsigned long)sh_runtime_addr[9];
    sh_runtime_api.api_mmput_async = (typeof(sh_runtime_api.api_mmput_async))(unsigned long)sh_runtime_addr[10];
    sh_runtime_api.api_security_binder_set_context_mgr = (typeof(sh_runtime_api.api_security_binder_set_context_mgr))(unsigned long)sh_runtime_addr[11];
    sh_runtime_api.api_security_binder_transaction = (typeof(sh_runtime_api.api_security_binder_transaction))(unsigned long)sh_runtime_addr[12];
    sh_runtime_api.api_security_binder_transfer_binder = (typeof(sh_runtime_api.api_security_binder_transfer_binder))(unsigned long)sh_runtime_addr[13];
    sh_runtime_api.api_security_binder_transfer_file = (typeof(sh_runtime_api.api_security_binder_transfer_file))(unsigned long)sh_runtime_addr[14];
    sh_runtime_api.api_security_cred_getsecid = (typeof(sh_runtime_api.api_security_cred_getsecid))(unsigned long)sh_runtime_addr[15];
    sh_runtime_api.api_security_release_secctx = (typeof(sh_runtime_api.api_security_release_secctx))(unsigned long)sh_runtime_addr[16];
    sh_runtime_api.api_security_secid_to_secctx = (typeof(sh_runtime_api.api_security_secid_to_secctx))(unsigned long)sh_runtime_addr[17];
    sh_runtime_api.api_task_work_add = (typeof(sh_runtime_api.api_task_work_add))(unsigned long)sh_runtime_addr[18];
    sh_runtime_api.api_zap_page_range = (typeof(sh_runtime_api.api_zap_page_range))(unsigned long)sh_runtime_addr[19];
    return &sh_runtime_api;
}
typeof(__list_lru_init) *ace5_api___list_lru_init;
typeof(__wake_up_pollfree) *ace5_api___wake_up_pollfree;
typeof(close_fd_get_file) *ace5_api_close_fd_get_file;
typeof(has_capability_noaudit) *ace5_api_has_capability_noaudit;
typeof(list_lru_add) *ace5_api_list_lru_add;
typeof(list_lru_count_node) *ace5_api_list_lru_count_node;
typeof(list_lru_del) *ace5_api_list_lru_del;
typeof(list_lru_destroy) *ace5_api_list_lru_destroy;
typeof(list_lru_isolate) *ace5_api_list_lru_isolate;
typeof(list_lru_walk_node) *ace5_api_list_lru_walk_node;
typeof(mmput_async) *ace5_api_mmput_async;
typeof(security_binder_set_context_mgr) *ace5_api_security_binder_set_context_mgr;
typeof(security_binder_transaction) *ace5_api_security_binder_transaction;
typeof(security_binder_transfer_binder) *ace5_api_security_binder_transfer_binder;
typeof(security_binder_transfer_file) *ace5_api_security_binder_transfer_file;
typeof(security_cred_getsecid) *ace5_api_security_cred_getsecid;
typeof(security_release_secctx) *ace5_api_security_release_secctx;
typeof(security_secid_to_secctx) *ace5_api_security_secid_to_secctx;
typeof(task_work_add) *ace5_api_task_work_add;
typeof(zap_page_range) *ace5_api_zap_page_range;
int ace5_private_api_init(void)
{
    const struct sheng_hmos_ipc_api_v1 *api = __symbol_get("sheng_hmos_ipc_api_v1");
    int api_is_runtime = 0;
    if (!api) {
        api = sh_runtime_api_get();
        if (!api) {
            pr_err("SHENG_IPC missing typed kernel API table and runtime kallsyms parameters\n");
            return -ENOENT;
        }
        api_is_runtime = 1;
        pr_info("SHENG_IPC using runtime kallsyms API table (module parameters a0..a19)\n");
    }
    if (api->magic != SHENG_HMOS_API_MAGIC || api->version != 1 || api->size != sizeof(*api)) {
        pr_err("SHENG_IPC kernel API table version/layout mismatch\n");
        if (!api_is_runtime)
            __symbol_put("sheng_hmos_ipc_api_v1");
        return -ELIBBAD;
    }
    if (!api->api___list_lru_init) return -ELIBBAD;
    ace5_api___list_lru_init = api->api___list_lru_init;
    pr_info("SHENG_IPC typed-canonical name=__list_lru_init address=%px\n", api->api___list_lru_init);
    if (!api->api___wake_up_pollfree) return -ELIBBAD;
    ace5_api___wake_up_pollfree = api->api___wake_up_pollfree;
    pr_info("SHENG_IPC typed-canonical name=__wake_up_pollfree address=%px\n", api->api___wake_up_pollfree);
    if (!api->api_close_fd_get_file) return -ELIBBAD;
    ace5_api_close_fd_get_file = api->api_close_fd_get_file;
    pr_info("SHENG_IPC typed-canonical name=close_fd_get_file address=%px\n", api->api_close_fd_get_file);
    if (!api->api_has_capability_noaudit) return -ELIBBAD;
    ace5_api_has_capability_noaudit = api->api_has_capability_noaudit;
    pr_info("SHENG_IPC typed-canonical name=has_capability_noaudit address=%px\n", api->api_has_capability_noaudit);
    if (!api->api_list_lru_add) return -ELIBBAD;
    ace5_api_list_lru_add = api->api_list_lru_add;
    pr_info("SHENG_IPC typed-canonical name=list_lru_add address=%px\n", api->api_list_lru_add);
    if (!api->api_list_lru_count_node) return -ELIBBAD;
    ace5_api_list_lru_count_node = api->api_list_lru_count_node;
    pr_info("SHENG_IPC typed-canonical name=list_lru_count_node address=%px\n", api->api_list_lru_count_node);
    if (!api->api_list_lru_del) return -ELIBBAD;
    ace5_api_list_lru_del = api->api_list_lru_del;
    pr_info("SHENG_IPC typed-canonical name=list_lru_del address=%px\n", api->api_list_lru_del);
    if (!api->api_list_lru_destroy) return -ELIBBAD;
    ace5_api_list_lru_destroy = api->api_list_lru_destroy;
    pr_info("SHENG_IPC typed-canonical name=list_lru_destroy address=%px\n", api->api_list_lru_destroy);
    if (!api->api_list_lru_isolate) return -ELIBBAD;
    ace5_api_list_lru_isolate = api->api_list_lru_isolate;
    pr_info("SHENG_IPC typed-canonical name=list_lru_isolate address=%px\n", api->api_list_lru_isolate);
    if (!api->api_list_lru_walk_node) return -ELIBBAD;
    ace5_api_list_lru_walk_node = api->api_list_lru_walk_node;
    pr_info("SHENG_IPC typed-canonical name=list_lru_walk_node address=%px\n", api->api_list_lru_walk_node);
    if (!api->api_mmput_async) return -ELIBBAD;
    ace5_api_mmput_async = api->api_mmput_async;
    pr_info("SHENG_IPC typed-canonical name=mmput_async address=%px\n", api->api_mmput_async);
    if (!api->api_security_binder_set_context_mgr) return -ELIBBAD;
    ace5_api_security_binder_set_context_mgr = api->api_security_binder_set_context_mgr;
    pr_info("SHENG_IPC typed-canonical name=security_binder_set_context_mgr address=%px\n", api->api_security_binder_set_context_mgr);
    if (!api->api_security_binder_transaction) return -ELIBBAD;
    ace5_api_security_binder_transaction = api->api_security_binder_transaction;
    pr_info("SHENG_IPC typed-canonical name=security_binder_transaction address=%px\n", api->api_security_binder_transaction);
    if (!api->api_security_binder_transfer_binder) return -ELIBBAD;
    ace5_api_security_binder_transfer_binder = api->api_security_binder_transfer_binder;
    pr_info("SHENG_IPC typed-canonical name=security_binder_transfer_binder address=%px\n", api->api_security_binder_transfer_binder);
    if (!api->api_security_binder_transfer_file) return -ELIBBAD;
    ace5_api_security_binder_transfer_file = api->api_security_binder_transfer_file;
    pr_info("SHENG_IPC typed-canonical name=security_binder_transfer_file address=%px\n", api->api_security_binder_transfer_file);
    if (!api->api_security_cred_getsecid) return -ELIBBAD;
    ace5_api_security_cred_getsecid = api->api_security_cred_getsecid;
    pr_info("SHENG_IPC typed-canonical name=security_cred_getsecid address=%px\n", api->api_security_cred_getsecid);
    if (!api->api_security_release_secctx) return -ELIBBAD;
    ace5_api_security_release_secctx = api->api_security_release_secctx;
    pr_info("SHENG_IPC typed-canonical name=security_release_secctx address=%px\n", api->api_security_release_secctx);
    if (!api->api_security_secid_to_secctx) return -ELIBBAD;
    ace5_api_security_secid_to_secctx = api->api_security_secid_to_secctx;
    pr_info("SHENG_IPC typed-canonical name=security_secid_to_secctx address=%px\n", api->api_security_secid_to_secctx);
    if (!api->api_task_work_add) return -ELIBBAD;
    ace5_api_task_work_add = api->api_task_work_add;
    pr_info("SHENG_IPC typed-canonical name=task_work_add address=%px\n", api->api_task_work_add);
    if (!api->api_zap_page_range) return -ELIBBAD;
    ace5_api_zap_page_range = api->api_zap_page_range;
    pr_info("SHENG_IPC typed-canonical name=zap_page_range address=%px\n", api->api_zap_page_range);

    return 0;
}

/* __nocfi call wrappers for raw kallsyms addresses (see private_api.h). */
int __nocfi ace5_call___list_lru_init(struct list_lru *lru, bool memcg_aware,
	struct lock_class_key *key, struct shrinker *shrinker)
{ return ace5_api___list_lru_init(lru, memcg_aware, key, shrinker); }
int __nocfi ace5_call_close_fd_get_file(unsigned int fd, struct file **res)
{ return ace5_api_close_fd_get_file(fd, res); }
bool __nocfi ace5_call_has_capability_noaudit(struct task_struct *t, int cap)
{ return ace5_api_has_capability_noaudit(t, cap); }
bool __nocfi ace5_call_list_lru_add(struct list_lru *lru, struct list_head *item)
{ return ace5_api_list_lru_add(lru, item); }
bool __nocfi ace5_call_list_lru_del(struct list_lru *lru, struct list_head *item)
{ return ace5_api_list_lru_del(lru, item); }
void __nocfi ace5_call_list_lru_destroy(struct list_lru *lru)
{ ace5_api_list_lru_destroy(lru); }
void __nocfi ace5_call_list_lru_isolate(struct list_lru_one *list, struct list_head *item)
{ ace5_api_list_lru_isolate(list, item); }
void __nocfi ace5_call_mmput_async(struct mm_struct *mm)
{ ace5_api_mmput_async(mm); }
int __nocfi ace5_call_security_binder_set_context_mgr(const struct cred *mgr)
{ return ace5_api_security_binder_set_context_mgr(mgr); }
int __nocfi ace5_call_security_binder_transaction(const struct cred *from, const struct cred *to)
{ return ace5_api_security_binder_transaction(from, to); }
int __nocfi ace5_call_security_binder_transfer_binder(const struct cred *from, const struct cred *to)
{ return ace5_api_security_binder_transfer_binder(from, to); }
int __nocfi ace5_call_security_binder_transfer_file(const struct cred *from, const struct cred *to,
	struct file *file)
{ return ace5_api_security_binder_transfer_file(from, to, file); }
void __nocfi ace5_call_security_cred_getsecid(const struct cred *c, u32 *secid)
{ ace5_api_security_cred_getsecid(c, secid); }
void __nocfi ace5_call_security_release_secctx(char *secdata, u32 seclen)
{ ace5_api_security_release_secctx(secdata, seclen); }
int __nocfi ace5_call_security_secid_to_secctx(u32 secid, char **secdata, u32 *seclen)
{ return ace5_api_security_secid_to_secctx(secid, secdata, seclen); }
int __nocfi ace5_call_task_work_add(struct task_struct *task, struct callback_head *twork,
	enum task_work_notify_mode mode)
{ return ace5_api_task_work_add(task, twork, mode); }
void __nocfi ace5_call_zap_page_range(struct vm_area_struct *vma, unsigned long address,
	unsigned long size)
{ ace5_api_zap_page_range(vma, address, size); }

/* Header inline helpers call these names before the alias macros apply. */
void __nocfi __wake_up_pollfree(struct wait_queue_head *head)
{ ace5_api___wake_up_pollfree(head); }
unsigned long __nocfi list_lru_count_node(struct list_lru *lru, int nid)
{ return ace5_api_list_lru_count_node(lru, nid); }
unsigned long __nocfi list_lru_walk_node(struct list_lru *lru, int nid,
    list_lru_walk_cb isolate, void *arg, unsigned long *nr)
{ return ace5_api_list_lru_walk_node(lru, nid, isolate, arg, nr); }
