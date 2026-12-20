/* SPDX-License-Identifier: GPL-3.0-or-later
 * One controlled ARM EABI call. Position the unmodified probe bytes at
 * the probe's virtual address. No C runtime, loader or extra memcpy.
 */
.syntax unified
.arm
.text
.global _start
_start:
    mov r0, #0
    ldr r1, =args
    mov r2, #12
    mov r7, #3
    svc #0
    cmp r0, #12
    bne fail
    ldm r1, {r4, r5, r6}    /* size, src offset, dst offset */
    cmp r4, #122880
    bhi fail
    cmp r5, #63
    bhi fail
    cmp r6, #63
    bhi fail
    ldr r1, =source
    add r1, r1, r5
    add r2, r4, #4
    mov r3, #0
1:  strb r3, [r1, r3]
    add r3, r3, #1
    cmp r3, r2
    blo 1b
    ldr r0, =target+64
    add r0, r0, r6
    mov r8, r0
    mov r2, r4
    bl memcpy
    cmp r0, r8
    bne fail
    mov r0, #1
    ldr r1, =target
    add r2, r4, #128
    mov r7, #4
    svc #0
    cmp r0, r2
    bne fail
    mov r0, #0
    b exit
fail:
    mov r0, #2
exit:
    mov r7, #1
    svc #0
    .ltorg

.org 0x7b0
.global memcpy
.type memcpy, %function
memcpy:
    .incbin "body.bin"
.size memcpy, .-memcpy

.bss
.balign 64
source: .space 122880 + 128
target: .space 122880 + 128
args:   .space 12
.section .note.GNU-stack,"",%progbits
