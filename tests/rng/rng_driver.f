c     Prints RANART after SEEDART, and IHASH, for tests/python/test_rng.py.
c     Reads from standard input: the seed of SEEDART, the number of RANART values,
c     then pairs (iseed, isalt) for IHASH until the end of the input.
      program rngdrv
      integer iseed, n, i, ia, ib, IHASH
      real RANART
      external RANART, IHASH
      COMMON/RNDF77/NSEED
      read(*,*) iseed, n
      call SEEDART(iseed)
      do i = 1, n
         write(*,'(ES24.16)') RANART(NSEED)
      end do
 10   read(*,*,end=20) ia, ib
      write(*,'(I12)') IHASH(ia, ib)
      goto 10
 20   end
