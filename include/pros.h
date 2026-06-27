#ifndef PROS_H
#define PROS_H

/* ── Output ─────────────────────────────────────────────────── */
void pros_print(const char *s);
void pros_print_green(const char *s);
void pros_print_cyan(const char *s);
void pros_print_red(const char *s);
void pros_println(void);
void pros_cls(void);
void pros_cls_theme(void);
void pros_set_color(int color);
void pros_print_col(const char *s);
void pros_print_int(int n);
char *pros_int_to_str(int n, char *buf);

/* ── Color constants (VGA 16-color) ─────────────────────────── */
#define COLOR_BLACK       0x00
#define COLOR_DARK_BLUE   0x01
#define COLOR_DARK_GREEN  0x02
#define COLOR_DARK_CYAN   0x03
#define COLOR_DARK_RED    0x04
#define COLOR_MAGENTA     0x05
#define COLOR_BROWN       0x06
#define COLOR_LIGHT_GRAY  0x07
#define COLOR_DARK_GRAY   0x08
#define COLOR_BLUE        0x09
#define COLOR_GREEN       0x0A
#define COLOR_CYAN        0x0B
#define COLOR_RED         0x0C
#define COLOR_PINK        0x0D
#define COLOR_YELLOW      0x0E
#define COLOR_WHITE       0x0F

/* ── Time ───────────────────────────────────────────────────── */
void pros_get_time(int *h, int *m, int *s);
void pros_wait(int ms);

/* ── Date (INT 0x21 AH=0x0B) ────────────────────────────────── */
void pros_get_date(int *cent, int *year, int *month, int *day);

/* ── File system (stable) ────────────────────────────────────── */
int  pros_fload(const char *name, int addr);
int  pros_fwrite(const char *name, int buf, int size);
int  pros_fexists(const char *name);
int  pros_fdel(const char *name);
int  pros_fsize(const char *name);
int  pros_flist(char *entries, long *total_size); /* returns entry count */

/* ── File system (dev-branch extensions) ─────────────────────── */
int  pros_ftouch(const char *name);
int  pros_frename(const char *old, const char *new_name);
void pros_chdir(const char *name);
void pros_chdir_parent(void);
int  pros_mkdir(const char *name);
int  pros_rmdir(const char *name);
int  pros_isdir(const char *name);
void pros_save_dir(void);
void pros_restore_dir(void);
int  pros_fload_huge(const char *name, int seg, int off);
int  pros_fwrite_huge(const char *name, int buf_seg, int buf_off, int size_lo, int size_hi);
int  pros_getdrive(void);

/* ── String utilities ───────────────────────────────────────── */
int   pros_strlen(const char *s);
char *pros_strcpy(char *dst, const char *src);
int   pros_strcmp(const char *a, const char *b);

/* ── Memory utilities ───────────────────────────────────────── */
void pros_memset(void *dst, int val, int count);
void pros_memcpy(void *dst, const void *src, int count);

/* ── Input ──────────────────────────────────────────────────── */
int pros_getkey(void);
int pros_keypressed(void);

/* ── Graphics (VGA mode 0x13: 320x200, 256 colors) ─────────── */
void pros_set_vmode(int mode);
void pros_outb(int port, int val);
void pros_plot(int x, int y, int color);
void pros_cls_gfx(int color);

/* Fixed-point math for graphics (4.12 format, 1.0 = 4096) */
int pros_fpmul(int a, int b);    /* (a*b)>>12 */
int pros_fpmul2(int a, int b);   /* 2*a*b in 4.12: (a*b)>>11 */

/* Optimized Mandelbrot kernel: returns escape iteration count (0..150)
   for complex point (cx, cy) given in 4.12 fixed-point. One call per
   pixel -- far faster than computing the inner loop in plain C. */
int pros_mandel(int cx, int cy);

/* ── System / Memory (INT 0x23) ─────────────────────────────── */
int  pros_sys_version(void);
int  pros_malloc(int bytes);       /* returns segment, or 0 on failure */
void pros_free(int seg);
int  pros_freemem(void);           /* returns low 16 bits of free bytes */
void pros_far_read(int src_seg, int src_off, void *dst, int count);
void pros_far_write(int dst_seg, int dst_off, void *src, int count);

/* ── Tasks (INT 0x23) ───────────────────────────────────────── */
int  pros_exec_ple(const char *name);     /* foreground, 0=ok -1=err */
int  pros_exec_ple_bg(const char *name);  /* background, returns task id or -1 */
void pros_task_exit(void);               /* does not return */
void pros_yield(void);
void pros_sleep(int ticks);              /* 1 tick ~= 55 ms */
int  pros_task_id(void);
int  pros_query_task(int id, int *base_seg); /* AX=state|flags, base segment via pointer */
int  pros_task_name(int id, char *dest);      /* dest must hold at least 16 bytes */
int  pros_getkey_yield(void);            /* blocking, yields while waiting */
void pros_kill_task(int id);

/* ── Mouse (INT 0x23 AH=0x20-0x25) ─────────────────────────── */
void pros_mouse_state(int *x, int *y, int *buttons);
void pros_mouse_hide(void);
void pros_mouse_show(void);
void pros_mouse_enable(int flag);  /* 1=enable 0=disable */
void pros_mouse_drag(int flag);    /* 1=enable drag-select 0=disable */

/* ── Limits ─────────────────────────────────────────────────── */
#define PROS_MAX_PROGRAM_SIZE  32768
#define PROS_LOAD_SEG          0x1000
#define PROS_LOAD_OFF          0x8000

#endif
