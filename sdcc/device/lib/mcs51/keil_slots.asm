;--------------------------------------------------------------------------
;  keil_slots.asm - C51 generic pointer register interfaces
;
;  This library is free software; you can redistribute it and/or modify it
;  under the terms of the GNU General Public License as published by the
;  Free Software Foundation; either version 2, or (at your option) any
;  later version.
;
;  This library is distributed in the hope that it will be useful,
;  but WITHOUT ANY WARRANTY; without even the implied warranty of
;  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
;  GNU General Public License for more details.
;
;  You should have received a copy of the GNU General Public License
;  along with this library; see the file COPYING. If not, write to the
;  Free Software Foundation, 51 Franklin Street, Fifth Floor, Boston,
;   MA 02110-1301, USA.
;
;  As a special exception, if you link this library with other files,
;  some of which are compiled with SDCC, to produce an executable,
;  this library does not by itself cause the resulting executable to
;  be covered by the GNU General Public License. This exception does
;  not however invalidate any other reasons why the executable file
;  might be covered by the GNU General Public License.
;--------------------------------------------------------------------------

	.area HOME    (CODE)
	.area GSINIT0 (CODE)
	.area GSINIT1 (CODE)
	.area GSINIT2 (CODE)
	.area GSINIT3 (CODE)
	.area GSINIT4 (CODE)
	.area GSINIT5 (CODE)
	.area GSINIT  (CODE)
	.area GSFINAL (CODE)
	.area CSEG    (CODE)

	.area HOME    (CODE)

	.globl __gptrget
	.globl __gptrput

; DPTR points to a three-byte slot in external memory. The low address
; byte is always in active R1, the high byte in R2 and the selector in R3.
__keil_gptrload::
	movx	a,@dptr
	mov	r3,a
	inc	dptr
	movx	a,@dptr
	mov	r2,a
	inc	dptr
	movx	a,@dptr
	mov	r1,a
	ret

__keil_gptrstore::
	mov	a,r3
	movx	@dptr,a
	inc	dptr
	mov	a,r2
	movx	@dptr,a
	inc	dptr
	mov	a,r1
	movx	@dptr,a
	ret

; Read or write a byte at the active pointer. A holds the value.
__keil_gptrgetbyte::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
	ljmp	__gptrget

__keil_gptrputbyte::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
	ljmp	__gptrput

; Effective address of the live triple plus a byte displacement in DPTR.
offset_addr:
	mov	a,dpl
	add	a,r1
	mov	dpl,a
	mov	a,dph
	addc	a,r2
	mov	dph,a
	mov	b,r3
	ret

; Read or write a byte with a displacement. Preserve the triple.
__keil_read_at::
__keil_gptrgetoff::
	lcall	offset_addr
	ljmp	__gptrget

__keil_gptrputoff::
	push	acc
	lcall	offset_addr
	pop	acc
	ljmp	__gptrput

; Four-byte values travel in R4 through R7, high first. The offset
; forms leave the base triple available for a later field reference.
__keil_gptrgetlongoff::
	lcall	offset_addr
	sjmp	read_long
__keil_gptrgetlong::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
read_long:
	lcall	__gptrget
	mov	r4,a
	inc	dptr
	lcall	__gptrget
	mov	r5,a
	inc	dptr
	lcall	__gptrget
	mov	r6,a
	inc	dptr
	lcall	__gptrget
	mov	r7,a
	ret

__keil_gptrputlongoff::
	lcall	offset_addr
	sjmp	write_long
__keil_gptrputlong::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
write_long:
	mov	a,r4
	lcall	__gptrput
	inc	dptr
	mov	a,r5
	lcall	__gptrput
	inc	dptr
	mov	a,r6
	lcall	__gptrput
	inc	dptr
	mov	a,r7
	ljmp	__gptrput

; Read a high-first word through R3:R2:R1. Return the two bytes in A:B.
__keil_gptrgetword::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
	lcall	__gptrget
	push	acc
	inc	dptr
	lcall	__gptrget
	mov	b,a
	pop	acc
	ret

; Write A:B at R3:R2:R1. The selector stays in R3 across both stores.
__keil_write_word::
__keil_gptrputword::
	mov	dpl,r1
	mov	dph,r2
	push	b
	mov	b,r3
	lcall	__gptrput
	inc	dptr
	pop	acc
	ljmp	__gptrput

; Add A:B bytes to the address in an XDATA slot. Return the old triple
; and leave carry from the high byte addition. Commit the low byte before
; sampling the high byte. A 16-bit decrement must preserve the low carry.
__keil_gptrpost::
	mov	r0,a
	movx	a,@dptr
	mov	r3,a
	inc	dptr
	inc	dptr
	movx	a,@dptr
	mov	r1,a
	add	a,b
	movx	@dptr,a
	mov	a,dpl
	dec	dpl
	jnz	post_high$
	dec	dph
post_high$:
	movx	a,@dptr
	mov	r2,a
	addc	a,r0
	movx	@dptr,a
	ret
