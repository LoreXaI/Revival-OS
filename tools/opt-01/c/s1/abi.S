/* SPDX-License-Identifier: GPL-3.0-or-later */
.syntax unified
.arm
.arch armv5te
.text
.global abi_check
.type abi_check, %function
abi_check:
 push {r4-r11,ip,lr}
 mov r4,#4
 mov r5,#5
 mov r6,#6
 mov r7,#7
 mov r8,#8
 mov r9,#9
 mov r10,#10
 mov r11,#11
 bl fill
 mov r0,#1
 cmp r4,#4
 cmpeq r5,#5
 cmpeq r6,#6
 cmpeq r7,#7
 cmpeq r8,#8
 cmpeq r9,#9
 cmpeq r10,#10
 cmpeq r11,#11
 moveq r0,#0
 pop {r4-r11,ip,pc}
.size abi_check,.-abi_check
.section .note.GNU-stack,"",%progbits
