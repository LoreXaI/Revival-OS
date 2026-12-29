.syntax unified
.arm
.arch armv5te
.text
.global fill
fill:
 cmp r2,#0
 bxeq lr
 push {r4-r7}
 ldmia r0,{r4-r6}
next:
 eor r7,r1,r1,ror #16
 lsr r7,r7,#8
 bic r7,r7,#0xff00
 eor r7,r7,r1,ror #8
 and r3,r1,#255
 rsb r3,r3,#256
 cmp r3,r2
 movhi r3,r2
 sub r2,r2,r3
 add r1,r1,r3
 cmp r3,#256
 bne tail
full:
 .rept U
 stmia r0!,{r4-r7}
 adds r7,r7,#0x01000000
 .endr
 bcc full
 b check
tail:
 stmia r0!,{r4-r7}
 add r7,r7,#0x01000000
 subs r3,r3,#1
 bne tail
check:
 cmp r2,#0
 bne next
 pop {r4-r7}
 bx lr

.section .note.GNU-stack,"",%progbits
