
LDMIA.ko:     file format elf32-littlearm


Disassembly of section .text:

00000824 <raid1_different>:
     824:	e3530a01 	cmp	r3, #4096	@ 0x1000
     828:	e1a0c000 	mov	ip, r0
     82c:	e92d47f0 	push	{r4, r5, r6, r7, r8, r9, sl, lr}
     830:	e1a00001 	mov	r0, r1
     834:	e1a01002 	mov	r1, r2
     838:	1a000012 	bne	888 <raid1_different+0x64>
     83c:	e1802002 	orr	r2, r0, r2
     840:	e3120003 	tst	r2, #3
     844:	1a00000f 	bne	888 <raid1_different+0x64>
     848:	e59c2180 	ldr	r2, [ip, #384]	@ 0x180
     84c:	e3120c02 	tst	r2, #512	@ 0x200
     850:	0a00000c 	beq	888 <raid1_different+0x64>
     854:	e1a0e003 	mov	lr, r3
     858:	e8b00078 	ldm	r0!, {r3, r4, r5, r6}
     85c:	e8b11380 	ldm	r1!, {r7, r8, r9, ip}
     860:	e1530007 	cmp	r3, r7
     864:	01540008 	cmpeq	r4, r8
     868:	01550009 	cmpeq	r5, r9
     86c:	0156000c 	cmpeq	r6, ip
     870:	1a000001 	bne	87c <raid1_different+0x58>
     874:	e25ee010 	subs	lr, lr, #16
     878:	1afffff6 	bne	858 <raid1_different+0x34>
     87c:	e25e0000 	subs	r0, lr, #0
     880:	13a00001 	movne	r0, #1
     884:	e8bd87f0 	pop	{r4, r5, r6, r7, r8, r9, sl, pc}
     888:	e1a02003 	mov	r2, r3
     88c:	ebfffffe 	bl	0 <memcmp>
     890:	e2500000 	subs	r0, r0, #0
     894:	13a00001 	movne	r0, #1
     898:	e8bd87f0 	pop	{r4, r5, r6, r7, r8, r9, sl, pc}

Disassembly of section .init.text:

Disassembly of section .plt:
