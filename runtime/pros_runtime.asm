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

; ── Internal data ─────────────────────────────────────────────────
__itoa_buf:  times 8 db 0
__minus_str: db '-', 0
__mz_zxsq:   dw 0
__mz_zysq:   dw 0
__k_ss:      dw 0
__k_sp:      dw 0
