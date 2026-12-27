;--------------------------------------------------------------------------
;  keil_moves.asm - overlapping C51 XDATA slot transfers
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

	.globl __keil_gptrload
	.globl __keil_gptrstore

; Both addresses are XDATA-specific. Snapshot every source byte before
; publishing any byte, even when the addresses are equal. The selector
; is data here. It is never interpreted or dereferenced.
; In: R6:R7 destination, R4:R5 source. Out: R3:R2:R1 original triple.
__keil_gptrmove::
	mov	dpl,r5
	mov	dph,r4
	lcall	__keil_gptrload
	mov	dpl,r7
	mov	dph,r6
	ljmp	__keil_gptrstore

; High-first two-byte value, e.g. the address of a CODE callback.
; In: R6:R7 destination, R4:R5 source. Out: R6:R7 original word.
__keil_wordmove::
	mov	dpl,r5
	mov	dph,r4
	movx	a,@dptr
	mov	r2,a
	inc	dptr
	movx	a,@dptr
	mov	r1,a
	mov	dpl,r7
	mov	dph,r6
	mov	a,r2
	mov	r6,a
	movx	@dptr,a
	inc	dptr
	mov	a,r1
	mov	r7,a
	movx	@dptr,a
	ret

; Keep the leading length byte while copying the following pointer.
; Publish only the triple. R7 returns the length. R3:R2:R1 still hold
; the pointer and the store leaves DPTR and A on its low byte.
__keil_descmove::
	mov	dpl,r5
	mov	dph,r4
	movx	a,@dptr
	mov	r0,a
	inc	dptr
	lcall	__keil_gptrload
	mov	dpl,r7
	mov	dph,r6
	mov	a,r0
	mov	r7,a
	ljmp	__keil_gptrstore
