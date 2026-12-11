OBJ=main.o amptsub.o art1f.o \
hijing1.383_ampt.o hipyset1.35.o zpc.o linana.o
F77=gfortran
# Fortran flags for every object and the link; e.g. make FFLAGS='-O0 --coverage'
FFLAGS=-O
CXX=g++

ampt: $(OBJ)
	$(F77) -o ampt $(FFLAGS) $(OBJ)

centrality_classifier: centrality_classifier.cpp
	$(CXX) -O3 -o centrality_classifier centrality_classifier.cpp

event_extractor: event_extractor.cpp
	$(CXX) -O2 -std=c++17 -o event_extractor event_extractor.cpp

main.o: main.f
	$(F77)  -c $(FFLAGS) main.f

amptsub.o: amptsub.f
	$(F77)  -c $(FFLAGS) amptsub.f

art1f.o: art1f.f
	$(F77)  -c $(FFLAGS) art1f.f

hijing1.383_ampt.o: hijing1.383_ampt.f
	$(F77)  -c $(FFLAGS) hijing1.383_ampt.f

hipyset1.35.o: hipyset1.35.f
	$(F77)  -c $(FFLAGS) hipyset1.35.f

zpc.o: zpc.f
	$(F77)  -c $(FFLAGS) zpc.f

linana.o: linana.f
	$(F77)  -c $(FFLAGS) linana.f

.PHONY: clean
clean:
	rm -f $(OBJ) ampt
