
C4.ko:     file format elf32-littlearm


Disassembly of section .text:

00000824 <raid1_different>:
     824:	e3530a01 	cmp	r3, #4096	@ 0x1000
     828:	e92d4070 	push	{r4, r5, r6, lr}
     82c:	e1a04001 	mov	r4, r1
     830:	e1a01002 	mov	r1, r2
     834:	1a00001e 	bne	8b4 <raid1_different+0x90>
     838:	e1a0e002 	mov	lr, r2
     83c:	e1822004 	orr	r2, r2, r4
     840:	e3120003 	tst	r2, #3
     844:	e1a0c004 	mov	ip, r4
     848:	1a000019 	bne	8b4 <raid1_different+0x90>
     84c:	e5900180 	ldr	r0, [r0, #384]	@ 0x180
     850:	e1a004a0 	lsr	r0, r0, #9
     854:	e2100001 	ands	r0, r0, #1
     858:	12845a01 	addne	r5, r4, #4096	@ 0x1000
     85c:	0a000014 	beq	8b4 <raid1_different+0x90>
     860:	e89c0018 	ldm	ip, {r3, r4}
     864:	e59e6000 	ldr	r6, [lr]
     868:	e59c1008 	ldr	r1, [ip, #8]
     86c:	e0233006 	eor	r3, r3, r6
     870:	e59e6004 	ldr	r6, [lr, #4]
     874:	e59c200c 	ldr	r2, [ip, #12]
     878:	e0244006 	eor	r4, r4, r6
     87c:	e1833004 	orr	r3, r3, r4
     880:	e59e4008 	ldr	r4, [lr, #8]
     884:	e28cc010 	add	ip, ip, #16
     888:	e0211004 	eor	r1, r1, r4
     88c:	e1833001 	orr	r3, r3, r1
     890:	e59e100c 	ldr	r1, [lr, #12]
     894:	e0222001 	eor	r2, r2, r1
     898:	e1933002 	orrs	r3, r3, r2
     89c:	18bd8070 	popne	{r4, r5, r6, pc}
     8a0:	e155000c 	cmp	r5, ip
     8a4:	e28ee010 	add	lr, lr, #16
     8a8:	1affffec 	bne	860 <raid1_different+0x3c>
     8ac:	e1a00003 	mov	r0, r3
     8b0:	e8bd8070 	pop	{r4, r5, r6, pc}
     8b4:	e1a02003 	mov	r2, r3
     8b8:	e1a00004 	mov	r0, r4
     8bc:	ebfffffe 	bl	0 <memcmp>
     8c0:	e2500000 	subs	r0, r0, #0
     8c4:	13a00001 	movne	r0, #1
     8c8:	e8bd8070 	pop	{r4, r5, r6, pc}

Disassembly of section .init.text:

Disassembly of section .plt:
