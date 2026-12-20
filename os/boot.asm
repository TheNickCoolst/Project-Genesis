; GENESIS-BOOT stage 1
; The virtual firmware loads this 512-byte sector at 0x1000 and jumps to _start.
; It reads a GEX1 header from LBA 1, loads the kernel payload from LBA 2,
; checks bounds and the FNV-1a integrity checksum, then jumps to the entry.
.equ MMIO_TX,   0x10000000
.equ MMIO_BLK,  0x10001000
.equ HDR_BUF,   0x3000
.equ LBA_HDR,   1
.equ LBA_PAY,   2
.equ GEX_MAGIC, 0x31584547
.equ RAM_LIMIT, 0x3ff000
.equ FNV_OFFSET, 0x811c9dc5
.equ FNV_PRIME,  0x01000193

.data
err_io:  .asciz "BOOT: disk I/O error\n"
err_hdr: .asciz "BOOT: invalid kernel header\n"
err_crc: .asciz "BOOT: kernel checksum mismatch\n"

.text
.global _start
_start:
  li r9, MMIO_BLK
  ; Read LBA 1 (kernel GEX header) to HDR_BUF.
  li r1, LBA_HDR
  sw r1, 0(r9)
  li r1, HDR_BUF
  sw r1, 4(r9)
  li r1, 1
  sw r1, 8(r9)
  sw r1, 12(r9)
  lw r1, 16(r9)
  bne r1, zero, fail_io

  li r10, HDR_BUF
  lw r1, 0(r10)
  li r2, GEX_MAGIC
  bne r1, r2, fail_hdr
  lw r1, 4(r10)
  li r2, 1
  bne r1, r2, fail_hdr

  lw r4, 8(r10)       ; entry
  lw r5, 12(r10)      ; load_addr
  lw r6, 16(r10)      ; code_size
  lw r7, 20(r10)      ; data_addr
  lw r8, 24(r10)      ; data_size
  lw r12, 28(r10)     ; expected FNV-1a checksum

  beq r6, zero, fail_hdr
  andi r1, r6, 3
  bne r1, zero, fail_hdr
  andi r1, r5, 3
  bne r1, zero, fail_hdr
  andi r1, r4, 3
  bne r1, zero, fail_hdr

  ; data_addr must equal load_addr + align16(code_size).
  addi r3, r6, 15
  andi r3, r3, -16
  add r2, r5, r3
  bne r2, r7, fail_hdr
  add r3, r3, r8       ; payload size = aligned code + data
  addi r11, r3, 511
  shri r11, r11, 9     ; payload sectors

  ; Read payload sectors from LBA 2 to load_addr.
  li r1, LBA_PAY
  sw r1, 0(r9)
  sw r5, 4(r9)
  sw r11, 8(r9)
  li r1, 1
  sw r1, 12(r9)
  lw r1, 16(r9)
  bne r1, zero, fail_io

  ; Bounds: load_addr + sectors*512 <= RAM_LIMIT
  shli r2, r11, 9
  add r2, r5, r2
  li r1, RAM_LIMIT
  bgt r2, r1, fail_hdr

  ; Entry must lie inside the code segment.
  bltu r4, r5, fail_hdr
  add r1, r5, r6
  bgeu r4, r1, fail_hdr

  ; FNV-1a 32-bit integrity check over payload bytes.
  li r10, FNV_OFFSET
  mov r2, r5
  mov r1, r3
  li r8, FNV_PRIME
crc_loop:
  beq r1, zero, crc_done
  lbu r7, 0(r2)
  xor r10, r10, r7
  mul r10, r10, r8
  addi r2, r2, 1
  addi r1, r1, -1
  j crc_loop
crc_done:
  bne r10, r12, fail_crc
  jr r4

fail_io:
  la r1, err_io
  j fail_print
fail_hdr:
  la r1, err_hdr
  j fail_print
fail_crc:
  la r1, err_crc
fail_print:
  li r9, MMIO_TX
print_loop:
  lbu r2, 0(r1)
  beq r2, zero, fail_halt
  sw r2, 0(r9)
  addi r1, r1, 1
  j print_loop
fail_halt:
  halt 1
