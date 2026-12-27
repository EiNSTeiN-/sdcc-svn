;--------------------------------------------------------------------------
;  keil_gptr.asm - C51 memory spaces and generic pointer comparison
;
;  Copyright (C) 2011, Maarten Brock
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

; SDCC invokes these helpers with the C51 tag in B and address in DPTR.
; Preserve carry, B, DPTR and R0 (in the current bank). Writes also
; preserve A. For an unrecognized tag C51 reads CODE and ignores writes.
__gptrget::
	mov	a,b
	jz	get8$
	dec	a
	jz	getx$
	xrl	a,#0xfd
	jz	get8$
	clr	a
	movc	a,@a+dptr
	ret
getx$:
	movx	a,@dptr
	ret
get8$:
	push	dph
	mov	dph,r0
	mov	r0,dpl
	jb	b.7,getpage$
	mov	a,@r0
	sjmp	getdone$
getpage$:
	movx	a,@r0
getdone$:
	mov	r0,dph
	pop	dph
	ret

__gptrput::
	push	acc
	mov	a,b
	jz	put8$
	dec	a
	jz	putx$
	xrl	a,#0xfd
	jz	put8$
	pop	acc
	ret
putx$:
	pop	acc
	movx	@dptr,a
	ret
put8$:
	pop	acc
	push	dph
	mov	dph,r0
	mov	r0,dpl
	jb	b.7,putpage$
	mov	@r0,a
	sjmp	putdone$
putpage$:
	movx	@r0,a
putdone$:
	mov	r0,dph
	pop	dph
	ret

; Compare every byte, including the selector at offset zero. XDATA:0
; and CODE:0 are distinct from the all-zero generic null pointer.
; The right operand was pushed in internal register order, low byte first.
___gptr_cmp::
	mov  a,sp
	add  a,#0xfc
	clr  c
	xch  a,r0
	push acc
	push dpl
	mov  a,dpl
	subb a,@r0
	mov  dpl,a
	inc  r0
	mov  a,dph
	subb a,@r0
	orl  dpl,a
	inc  r0
	mov  a,b
	subb a,@r0
	orl  a,dpl
; p2 < p1, return NZ and C
; p2 = p1, return Z and NC
; p2 > p1, return NZ and NC
	pop  dpl
	xch  a,r0
	pop  acc
	xch  a,r0
	ret
