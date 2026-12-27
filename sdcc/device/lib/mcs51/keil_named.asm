;--------------------------------------------------------------------------
;  keil_named.asm - C51 helpers with explicit register groups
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

	.globl __keil_gptrgetword
	.globl __keil_gptrload
	.globl __gptrget
	.globl __gptrput

; The native word reader uses B:A, while the existing SDCC
; __keil_gptrgetword interface uses A:B. Keep both entry points.
__keil_read_word::
	lcall	__keil_gptrgetword
	xch	a,b
	ret

; R3:R2:R1 = *(triple at DPTR) + B:R7, wrapping only the address.
__keil_load_plus::
	lcall	__keil_gptrload
	add	a,r7
	mov	r1,a
	mov	a,r2
	addc	a,b
	mov	r2,a
	ret

; Read four bytes from XDATA in bus order. A holds the last byte.
__keil_load_long0::
	movx	a,@dptr
	mov	r0,a
	inc	dptr
	movx	a,@dptr
	mov	r1,a
	inc	dptr
	movx	a,@dptr
	mov	r2,a
	inc	dptr
	movx	a,@dptr
	mov	r3,a
	ret

__keil_load_long::
	movx	a,@dptr
	mov	r4,a
	inc	dptr
	movx	a,@dptr
	mov	r5,a
	inc	dptr
	movx	a,@dptr
	mov	r6,a
	inc	dptr
	movx	a,@dptr
	mov	r7,a
	ret

; Forward stream: read one byte, write one byte, repeat. The two
; generic pointers may refer to different spaces. This operation
; deliberately observes the first store during the second read.
__keil_copy2::
	mov	dpl,r1
	mov	dph,r2
	mov	b,r3
	lcall	__gptrget
	mov	dpl,r0
	mov	dph,r4
	mov	b,r5
	lcall	__gptrput
	mov	dpl,r1
	mov	dph,r2
	inc	dptr
	mov	b,r3
	lcall	__gptrget
	mov	dpl,r0
	mov	dph,r4
	inc	dptr
	mov	b,r5
	ljmp	__gptrput
