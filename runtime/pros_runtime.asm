; ==================================================================
; pros_runtime.asm -- x16-PRos C runtime and API wrappers
; Included by the compiler-generated NASM file.
; CS = DS = ES = SS = 0x1000, program loaded at offset 0x8000.
; ==================================================================

; ── Entry point ───────────────────────────────────────────────────
; The kernel enters with CS=DS=ES=0x1000 but SS=0x0000 (kernel stack).
; That mismatch is fatal: BP-relative local accesses ([bp-2]) use SS while
; register-indirect accesses (lea bx,[bp-2]; mov [bx]) use DS -> two
; different physical addresses for the same local. Fix: make SS=DS for the
; duration of the program (private stack at the top of our own segment),
; saving/restoring the kernel stack so the return path still works.
_start:
    cli
    mov [__k_ss], ss
    mov [__k_sp], sp
    mov ax, cs
    mov ss, ax                ; SS = CS = DS = ES  -> consistent near pointers
    mov sp, 0xFFFE            ; private stack top within our segment
    sti
    call _main
    cli
    mov ss, [__k_ss]
    mov sp, [__k_sp]
    sti
    ret

; ── INT 0x21 Output API ───────────────────────────────────────────

; void pros_print(const char *s)
_pros_print:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x01
    int 0x21
    pop si
    pop bp
    ret

; void pros_print_green(const char *s)
_pros_print_green:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x02
    int 0x21
    pop si
    pop bp
    ret

; void pros_print_cyan(const char *s)
_pros_print_cyan:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x03
    int 0x21
    pop si
    pop bp
    ret

; void pros_print_red(const char *s)
_pros_print_red:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x04
    int 0x21
    pop si
    pop bp
    ret

; void pros_println(void)
_pros_println:
    mov ah, 0x05
    int 0x21
    ret

; void pros_cls(void)
_pros_cls:
    mov ah, 0x06
    int 0x21
    ret

; void pros_set_color(int color)
_pros_set_color:
    push bp
    mov bp, sp
    mov bx, [bp+4]
    mov ah, 0x07
    int 0x21
    pop bp
    ret

; void pros_print_col(const char *s)
_pros_print_col:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x08
    int 0x21
    pop si
    pop bp
    ret

; void pros_get_time(int *h, int *m, int *s)
_pros_get_time:
    push bp
    mov bp, sp
    push si
    push bx
    mov ah, 0x0A
    int 0x21
    ; CH=hours CL=minutes DH=seconds
    mov bx, [bp+4]
    xor ah, ah
    mov al, ch
    mov [bx], ax
    mov bx, [bp+6]
    mov al, cl
    mov [bx], ax
    mov bx, [bp+8]
    mov al, dh
    mov [bx], ax
    pop bx
    pop si
    pop bp
    ret

; void pros_get_date(int *cent, int *year, int *month, int *day)
; INT 0x21 AH=0x0B -> CH=century CL=year DH=month DL=day
_pros_get_date:
    push bp
    mov bp, sp
    push bx
    mov ah, 0x0B
    int 0x21
    mov bx, [bp+4]      ; *cent
    xor ah, ah
    mov al, ch
    mov [bx], ax
    mov bx, [bp+6]      ; *year
    mov al, cl
    mov [bx], ax
    mov bx, [bp+8]      ; *month
    mov al, dh
    mov [bx], ax
    mov bx, [bp+10]     ; *day
    mov al, dl
    mov [bx], ax
    pop bx
    pop bp
    ret

; void pros_wait(int ms)  -- BIOS wait, good enough for frame pacing
_pros_wait:
    push bp
    mov bp, sp
    push bx
    mov ax, [bp+4]
    mov bx, 1000
    mul bx                    ; DX:AX = milliseconds * 1000 usec
    mov cx, dx
    mov dx, ax
    mov ah, 0x86
    int 0x15
    pop bx
    pop bp
    ret

; void pros_cls_theme(void)
_pros_cls_theme:
    mov ah, 0x0C
    int 0x21
    ret

; ── INT 0x22 File System API ──────────────────────────────────────

; int pros_flist(char *entries, long *total_size)
; Returns the number of 18-byte entries, or -1 on error.
_pros_flist:
    push bp
    mov bp, sp
    push si
    push di
    mov si, [bp+4]
    mov ah, 0x01
    int 0x22
    jc .error
    mov di, [bp+6]
    test di, di
    jz .no_size
    mov [di], bx
    mov [di+2], cx
.no_size:
    mov ax, dx
    jmp .done
.error:
    mov ax, -1
.done:
    pop di
    pop si
    pop bp
    ret

; int pros_fload(const char *name, int addr)  -- returns file size or -1
_pros_fload:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov cx, [bp+6]
    mov ah, 0x02
    int 0x22
    jc .err
    mov ax, bx
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_fwrite(const char *name, int buf, int size)  -- 0=ok, -1=err
_pros_fwrite:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov bx, [bp+6]
    mov cx, [bp+8]
    mov ah, 0x03
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_fexists(const char *name)  -- 1=yes, 0=no
_pros_fexists:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x04
    int 0x22
    jc .no
    mov ax, 1
    pop si
    pop bp
    ret
.no:
    xor ax, ax
    pop si
    pop bp
    ret

; int pros_ftouch(const char *name)  -- AH=0x05, 0=ok -1=err
_pros_ftouch:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x05
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_fdel(const char *name)  -- 0=ok, -1=err
_pros_fdel:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x06
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_frename(const char *old, const char *new_name)  -- AH=0x07, SI=old BX=new
_pros_frename:
    push bp
    mov bp, sp
    push si
    push bx
    mov si, [bp+4]      ; old name
    mov bx, [bp+6]      ; new name
    mov ah, 0x07
    int 0x22
    jc .err
    xor ax, ax
    pop bx
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop bx
    pop si
    pop bp
    ret

; int pros_fsize(const char *name)  -- size in bytes, -1=err
_pros_fsize:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x08
    int 0x22
    jc .err
    mov ax, bx
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; void pros_chdir(const char *name)  -- AH=0x09, SI=name
_pros_chdir:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x09
    int 0x22
    pop si
    pop bp
    ret

; void pros_chdir_parent(void)  -- AH=0x0A
_pros_chdir_parent:
    mov ah, 0x0A
    int 0x22
    ret

; int pros_mkdir(const char *name)  -- AH=0x0B, SI, ret 0/-1
_pros_mkdir:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x0B
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_rmdir(const char *name)  -- AH=0x0C, SI, ret 0/-1
_pros_rmdir:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x0C
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_isdir(const char *name)  -- AH=0x0D, SI, ret 1=yes 0=no
_pros_isdir:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x0D
    int 0x22
    jc .yes
    xor ax, ax
    pop si
    pop bp
    ret
.yes:
    mov ax, 1
    pop si
    pop bp
    ret

; void pros_save_dir(void)  -- AH=0x0E
_pros_save_dir:
    mov ah, 0x0E
    int 0x22
    ret

; void pros_restore_dir(void)  -- AH=0x0F
_pros_restore_dir:
    mov ah, 0x0F
    int 0x22
    ret

; int pros_fload_huge(const char *name, int seg, int off)
;   AH=0x10, SI=name, DX=seg, CX=off. ret 0/-1
_pros_fload_huge:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]      ; name
    mov dx, [bp+6]      ; seg
    mov cx, [bp+8]      ; off
    mov ah, 0x10
    int 0x22
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_fwrite_huge(const char *name, int buf_seg, int buf_off, int size_lo, int size_hi)
;   AH=0x13, SI=name, DX=src_seg, CX=src_off, BX=size_lo, DI=size_hi
;   Note: size_hi=0 for files <64KB. ret 0/-1
_pros_fwrite_huge:
    push bp
    mov bp, sp
    push si
    push di
    push bx
    mov si, [bp+4]      ; name
    mov dx, [bp+6]      ; src_seg
    mov cx, [bp+8]      ; src_off
    mov bx, [bp+10]     ; size_lo
    mov di, [bp+12]     ; size_hi
    mov ah, 0x13
    int 0x22
    jc .err
    xor ax, ax
    pop bx
    pop di
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop bx
    pop di
    pop si
    pop bp
    ret

; int pros_getdrive(void)  -- AH=0x14, ret AL=drive letter
_pros_getdrive:
    mov ah, 0x14
    int 0x22
    xor ah, ah          ; return AL only (zero-extend to AX)
    ret

; ── INT 0x23 System API ───────────────────────────────────────────

; int pros_sys_version(void)  -- AH=0x00, ret AX=version
_pros_sys_version:
    mov ah, 0x00
    int 0x23
    ret

; int pros_malloc(int bytes)  -- AH=0x01, BX=bytes, ret AX=segment or 0
_pros_malloc:
    push bp
    mov bp, sp
    push bx
    mov bx, [bp+4]      ; bytes
    mov ah, 0x01
    int 0x23
    jc .fail
    pop bx
    pop bp
    ret                 ; AX = segment
.fail:
    xor ax, ax
    pop bx
    pop bp
    ret

; void pros_free(int seg)  -- AH=0x02, AX=segment
_pros_free:
    push bp
    mov bp, sp
    mov ax, [bp+4]      ; seg
    mov ah, 0x02
    int 0x23
    pop bp
    ret

; int pros_freemem(void)  -- AH=0x03, ret AX=low word of free bytes (DX:AX)
_pros_freemem:
    mov ah, 0x03
    int 0x23
    ; DX:AX = free bytes; return low word in AX (fits 16-bit)
    ret

; ── Far memory helpers ────────────────────────────────────────────

; void pros_far_read(int src_seg, int src_off, void *dst, int count)
;   Copies count bytes from src_seg:src_off into ds:dst
_pros_far_read:
    push bp
    mov bp, sp
    push es
    push si
    push di
    mov ax, [bp+4]      ; src_seg
    mov es, ax
    mov si, [bp+6]      ; src_off
    mov di, [bp+8]      ; dst (in current DS)
    mov cx, [bp+10]     ; count
    cld
    rep movsb
    pop di
    pop si
    pop es
    pop bp
    ret

; void pros_far_write(int dst_seg, int dst_off, void *src, int count)
;   Copies count bytes from ds:src into dst_seg:dst_off
_pros_far_write:
    push bp
    mov bp, sp
    push es
    push si
    push di
    mov ax, [bp+4]      ; dst_seg
    mov es, ax
    mov di, [bp+6]      ; dst_off
    mov si, [bp+8]      ; src (in current DS)
    mov cx, [bp+10]     ; count
    cld
    rep movsb
    pop di
    pop si
    pop es
    pop bp
    ret

; ── Task API (INT 0x23) ───────────────────────────────────────────

; int pros_exec_ple(const char *name)  -- AH=0x10, SI=name, ret 0/-1
_pros_exec_ple:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x10
    int 0x23
    jc .err
    xor ax, ax
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; int pros_exec_ple_bg(const char *name)  -- AH=0x11, SI=name, ret task_id or -1
_pros_exec_ple_bg:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    mov ah, 0x11
    int 0x23
    jc .err
    ; AX = task id
    pop si
    pop bp
    ret
.err:
    mov ax, 0xFFFF
    pop si
    pop bp
    ret

; void pros_task_exit(void)  -- AH=0x12 (does not return)
_pros_task_exit:
    mov ah, 0x12
    int 0x23
    ; does not return

; void pros_yield(void)  -- AH=0x13
_pros_yield:
    mov ah, 0x13
    int 0x23
    ret

; void pros_sleep(int ticks)  -- AH=0x14, CX=ticks
_pros_sleep:
    push bp
    mov bp, sp
    mov cx, [bp+4]      ; ticks
    mov ah, 0x14
    int 0x23
    pop bp
    ret

; int pros_task_id(void)  -- AH=0x15, ret AX (AL=id, AH=0)
_pros_task_id:
    mov ah, 0x15
    int 0x23
    ; AL = task id, zero-extended to AX already (kernel sets AH=0)
    ret

; int pros_query_task(int id, int *base_seg)
; Returns AL=state/AH=flags, or -1 on invalid id.
_pros_query_task:
    push bp
    mov bp, sp
    push bx
    push di
    mov bx, [bp+4]
    mov ah, 0x17
    int 0x23
    jc .error
    mov di, [bp+6]
    test di, di
    jz .done
    mov [di], cx
    jmp .done
.error:
    mov ax, -1
.done:
    pop di
    pop bx
    pop bp
    ret

; int pros_task_name(int id, char *dest)
_pros_task_name:
    push bp
    mov bp, sp
    push bx
    push di
    mov bx, [bp+4]
    mov di, [bp+6]
    mov ah, 0x19
    int 0x23
    jc .error
    xor ax, ax
    jmp .done
.error:
    mov ax, -1
.done:
    pop di
    pop bx
    pop bp
    ret

; int pros_getkey_yield(void)  -- AH=0x16, ret AX=key
_pros_getkey_yield:
    mov ah, 0x16
    int 0x23
    ret

; void pros_kill_task(int id)  -- AH=0x18, BL=id
_pros_kill_task:
    push bp
    mov bp, sp
    push bx
    mov bx, [bp+4]      ; id (use BL)
    mov ah, 0x18
    int 0x23
    pop bx
    pop bp
    ret

; ── Mouse API (INT 0x23) ──────────────────────────────────────────

; void pros_mouse_state(int *x, int *y, int *buttons)
;   AH=0x20 -> AX=x BX=y CL=buttons CH=visibility
_pros_mouse_state:
    push bp
    mov bp, sp
    push bx
    push di
    mov ah, 0x20
    int 0x23
    ; AX=x, BX=y, CL=buttons — save before any register use
    push ax             ; save x
    push bx             ; save y
    push cx             ; save buttons/vis
    mov di, [bp+4]      ; *x
    pop cx              ; cx = buttons/vis
    pop bx              ; bx = y
    pop ax              ; ax = x
    mov [di], ax        ; *x = AX
    mov di, [bp+6]      ; *y
    mov [di], bx        ; *y = BX
    mov di, [bp+8]      ; *buttons
    xor ch, ch
    mov [di], cx        ; *buttons = CL (zero-extended)
    pop di
    pop bx
    pop bp
    ret

; void pros_mouse_hide(void)  -- AH=0x22
_pros_mouse_hide:
    mov ah, 0x22
    int 0x23
    ret

; void pros_mouse_show(void)  -- AH=0x23
_pros_mouse_show:
    mov ah, 0x23
    int 0x23
    ret

; void pros_mouse_enable(int flag)  -- AH=0x24, AL=flag
_pros_mouse_enable:
    push bp
    mov bp, sp
    mov ax, [bp+4]      ; flag in AL
    mov ah, 0x24
    int 0x23
    pop bp
    ret

; void pros_mouse_drag(int flag)  -- AH=0x25, AL=flag
_pros_mouse_drag:
    push bp
    mov bp, sp
    mov ax, [bp+4]      ; flag in AL
    mov ah, 0x25
    int 0x23
    pop bp
    ret

; ── Utility functions ─────────────────────────────────────────────

; void pros_print_int(int n)  -- print decimal integer
_pros_print_int:
    push bp
    mov bp, sp
    push si
    push di
    push bx

    mov ax, [bp+4]
    mov di, __itoa_buf + 6
    mov byte [di], 0

    test ax, ax
    jge .pos
    neg ax
    push ax
    mov si, __minus_str
    mov ah, 0x01
    int 0x21
    pop ax

.pos:
    mov bx, 10
.loop:
    xor dx, dx
    div bx
    add dl, '0'
    dec di
    mov [di], dl
    test ax, ax
    jnz .loop

    mov si, di
    mov ah, 0x01
    int 0x21

    pop bx
    pop di
    pop si
    pop bp
    ret

; char *pros_int_to_str(int n, char *buf)  -- returns buf
_pros_int_to_str:
    push bp
    mov bp, sp
    push di
    push bx

    mov ax, [bp+4]
    mov di, [bp+6]

    test ax, ax
    jge .pos2
    neg ax
    mov byte [di], '-'
    inc di

.pos2:
    push di            ; save start
    add di, 6          ; work from end of 6-char buffer
    mov byte [di], 0
    dec di
    mov bx, 10
.loop2:
    xor dx, dx
    div bx
    add dl, '0'
    mov [di], dl
    dec di
    test ax, ax
    jnz .loop2

    ; copy from di+1 to saved start
    inc di
    pop bx             ; bx = dest start
    push bx
.copy:
    mov al, [di]
    mov [bx], al
    inc di
    inc bx
    test al, al
    jnz .copy

    pop ax             ; return buf
    pop bx
    pop di
    pop bp
    ret

; int pros_strlen(const char *s)
_pros_strlen:
    push bp
    mov bp, sp
    push si
    mov si, [bp+4]
    xor ax, ax
.loop3:
    cmp byte [si], 0
    je .done3
    inc si
    inc ax
    jmp .loop3
.done3:
    pop si
    pop bp
    ret

; char *pros_strcpy(char *dst, const char *src)
_pros_strcpy:
    push bp
    mov bp, sp
    push si
    push di
    mov di, [bp+4]
    mov si, [bp+6]
.loop4:
    mov al, [si]
    mov [di], al
    inc si
    inc di
    test al, al
    jnz .loop4
    mov ax, [bp+4]
    pop di
    pop si
    pop bp
    ret

; int pros_strcmp(const char *a, const char *b)
_pros_strcmp:
    push bp
    mov bp, sp
    push si
    push di
    mov si, [bp+4]
    mov di, [bp+6]
.loop5:
    mov al, [si]
    mov bl, [di]
    cmp al, bl
    jne .ne
    test al, al
    jz .eq
    inc si
    inc di
    jmp .loop5
.eq:
    xor ax, ax
    jmp .done5
.ne:
    movsx ax, al
    movsx bx, bl
    sub ax, bx
.done5:
    pop di
    pop si
    pop bp
    ret

; void pros_memset(void *dst, int val, int count)
_pros_memset:
    push bp
    mov bp, sp
    push di
    mov di, [bp+4]
    mov ax, [bp+6]
    mov cx, [bp+8]
    cld
    rep stosb
    pop di
    pop bp
    ret

; void pros_memcpy(void *dst, const void *src, int count)
_pros_memcpy:
    push bp
    mov bp, sp
    push si
    push di
    mov di, [bp+4]
    mov si, [bp+6]
    mov cx, [bp+8]
    cld
    rep movsb
    pop di
    pop si
    pop bp
    ret

; int pros_getkey(void)  -- returns BIOS key code (AX from INT 16h AH=0)
_pros_getkey:
    xor ah, ah
    int 0x16
    ret

; int pros_keypressed(void)  -- 1 if key in buffer, 0 otherwise
_pros_keypressed:
    mov ah, 0x01
    int 0x16
    jz .no
    mov ax, 1
    ret
.no:
    xor ax, ax
    ret

; ── Graphics (VGA mode 0x13: 320x200, 256 colors) ────────────────

; void pros_set_vmode(int mode)  -- e.g. 0x13 for 320x200, 0x12 for 640x480
_pros_set_vmode:
    push bp
    mov bp, sp
    mov ax, [bp+4]
    int 0x10
    pop bp
    ret

; void pros_outb(int port, int val)  -- write byte to I/O port
_pros_outb:
    push bp
    mov bp, sp
    push dx
    mov dx, [bp+4]
    mov al, [bp+6]
    out dx, al
    pop dx
    pop bp
    ret

; void pros_plot(int x, int y, int color)  -- plot pixel in mode 0x13
_pros_plot:
    push bp
    mov bp, sp
    push es
    push di
    push bx
    mov ax, [bp+6]       ; y
    mov bx, 320
    mul bx               ; AX = y * 320
    add ax, [bp+4]       ; + x
    mov di, ax
    mov ax, 0xA000
    mov es, ax
    mov al, [bp+8]       ; color (low byte)
    mov [es:di], al
    pop bx
    pop di
    pop es
    pop bp
    ret

; void pros_cls_gfx(int color)  -- fill entire 320x200 screen with one color
_pros_cls_gfx:
    push bp
    mov bp, sp
    push es
    push di
    mov ax, 0xA000
    mov es, ax
    xor di, di
    mov al, [bp+4]
    mov cx, 64000
    cld
    rep stosb
    pop di
    pop es
    pop bp
    ret

; int pros_fpmul(int a, int b)  -- 4.12 fixed-point multiply: (a*b)>>12
_pros_fpmul:
    push bp
    mov bp, sp
    mov ax, [bp+4]
    imul word [bp+6]
    shrd ax, dx, 12
    pop bp
    ret

; int pros_fpmul2(int a, int b)  -- 4.12 fixed-point 2*a*b: (a*b)>>11
_pros_fpmul2:
    push bp
    mov bp, sp
    mov ax, [bp+4]
    imul word [bp+6]
    shrd ax, dx, 11
    pop bp
    ret

; int pros_mandel(int cx, int cy)  -- Mandelbrot escape iteration count
; Inlined fixed-point (4.12) kernel, ported from mandel.asm. One call
; per pixel instead of thousands of per-operation calls. Returns 0..150.
_pros_mandel:
    push bp
    mov bp, sp
    push si
    push di
    push bx
    xor si, si               ; zx = 0
    xor di, di               ; zy = 0
    xor cx, cx               ; iter = 0
.iter:
    mov ax, si
    imul si
    shrd ax, dx, 12          ; zx_sq = (zx*zx)>>12
    mov [__mz_zxsq], ax
    mov ax, di
    imul di
    shrd ax, dx, 12          ; zy_sq = (zy*zy)>>12
    mov [__mz_zysq], ax
    mov dx, [__mz_zxsq]
    add dx, [__mz_zysq]
    cmp dx, 16384            ; escape if zx_sq + zy_sq > 4.0
    jg .done
    mov ax, si
    imul di
    shrd ax, dx, 11          ; 2*zx*zy
    add ax, [bp+6]           ; + cy
    mov bx, ax               ; new zy
    mov ax, [__mz_zxsq]
    sub ax, [__mz_zysq]
    add ax, [bp+4]           ; zx_sq - zy_sq + cx
    mov si, ax               ; new zx
    mov di, bx               ; new zy
    inc cx
    cmp cx, 150
    jl .iter
.done:
    mov ax, cx               ; return iter count
    pop bx
    pop di
    pop si
    pop bp
    ret

; ── 32-bit arithmetic helpers ─────────────────────────────────────
; Inputs use DX:AX for the left operand and CX:BX for the right.

; DX:AX = low 32 bits of (DX:AX * CX:BX)
__long_mul:
    push si
    push di
    mov si, ax                  ; left low
    mov di, dx                  ; left high
    mul bx                      ; left.low * right.low
    push ax                     ; result low
    push dx                     ; base result high
    mov ax, si
    mul cx                      ; low word of left.low * right.high
    mov cx, ax
    mov ax, di
    mul bx                      ; low word of left.high * right.low
    add ax, cx
    pop dx
    add dx, ax
    pop ax
    pop di
    pop si
    ret

; Unsigned division. Quotient -> DX:AX, remainder -> CX:BX.
__ulong_divmod:
    push bp
    push si
    push di
    mov si, cx
    or si, bx
    jz .divide_by_zero
    xor si, si                  ; remainder low
    xor di, di                  ; remainder high
    mov bp, 32
.loop:
    shl ax, 1
    rcl dx, 1
    rcl si, 1
    rcl di, 1
    cmp di, cx
    jb .next
    ja .subtract
    cmp si, bx
    jb .next
.subtract:
    sub si, bx
    sbb di, cx
    or ax, 1
.next:
    dec bp
    jnz .loop
    mov bx, si
    mov cx, di
    jmp .done
.divide_by_zero:
    xor ax, ax
    xor dx, dx
    xor bx, bx
    xor cx, cx
.done:
    pop di
    pop si
    pop bp
    ret

; Signed division. Quotient -> DX:AX, remainder -> CX:BX.
__long_divmod:
    push si
    push di
    xor si, si                  ; bit 0: dividend negative, bit 1: divisor negative
    test dx, 0x8000
    jz .dividend_positive
    or si, 1
    neg ax
    adc dx, 0
    neg dx
.dividend_positive:
    test cx, 0x8000
    jz .divisor_positive
    or si, 2
    neg bx
    adc cx, 0
    neg cx
.divisor_positive:
    call __ulong_divmod
    mov di, si
    and di, 3
    cmp di, 1
    je .negate_quotient
    cmp di, 2
    jne .quotient_done
.negate_quotient:
    neg ax
    adc dx, 0
    neg dx
.quotient_done:
    test si, 1
    jz .remainder_done
    neg bx
    adc cx, 0
    neg cx
.remainder_done:
    pop di
    pop si
    ret

; ── Internal data ─────────────────────────────────────────────────
__itoa_buf:  times 8 db 0
__minus_str: db '-', 0
__mz_zxsq:   dw 0
__mz_zysq:   dw 0
__k_ss:      dw 0
__k_sp:      dw 0
