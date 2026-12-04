TARGET = PEs-HB

SRC = modules.f90 fe.f90 fkfun.f90 kinsol.f90 \
      muA.f90 readinput.f90 solve.f90 fractions.f90 \
      main.f90 muB.f90 muNa.f90 allocation.f90 \
      electroneutroalpha.f90 electroneutrobeta.f90 \
      muH.f90 muOH.f90

OBJ = $(SRC:.f90=.o)

# ------------------------------------------------------------
# Compiler and compilation flags
# ------------------------------------------------------------
FF ?= mpif90
FFLAGS = -O3

GIT_VERSION := $(shell git describe --abbrev=6 --dirty --always \
                 --tags 2>/dev/null || echo "unknown")
GFLAGS = -cpp -D_VERSION=\"$(GIT_VERSION)\"

# ------------------------------------------------------------
# Libraries and sundials configuration
# ------------------------------------------------------------
# Use conda environment by default, otherwise /usr/local 
SUNDIALS_PREFIX ?= $(if $(CONDA_PREFIX),$(CONDA_PREFIX),/usr/local)
SUNDIALS_LIBDIR ?= $(SUNDIALS_PREFIX)/lib

LFLAGS = -L$(SUNDIALS_LIBDIR)

# Runtime library search path (set RPATH= to disable it)
RPATH ?= $(SUNDIALS_LIBDIR)

ifneq ($(strip $(RPATH)),)
LFLAGS += -Wl,-rpath,$(RPATH)
endif

LIBS = -lsundials_fkinsol -lsundials_kinsol \
       -lsundials_fnvecserial -lsundials_nvecserial \
       -lm

# Additional libraries supplied by the user
LIBS += $(EXTRA_LIBS)

# ------------------------------------------------------------
# Installation
# ------------------------------------------------------------

PREFIX ?= $(if $(CONDA_PREFIX),$(CONDA_PREFIX),$(HOME)/.local)
BINDIR ?= $(PREFIX)/bin

# ------------------------------------------------------------
# Build
# ------------------------------------------------------------

.PHONY: all install uninstall clean realclean

all: $(TARGET)

$(TARGET): $(OBJ)
	$(FF) -o $@ $(OBJ) $(LFLAGS) $(LIBS)

# Compile individual Fortran files
%.o: %.f90
	$(FF) -c $(FFLAGS) $(GFLAGS) $< -o $@

# All files are compiled if module.f90 is changed, since it
# defines the modules schema
$(filter-out modules.o,$(OBJ)): modules.o

# ------------------------------------------------------------
# Installation
# ------------------------------------------------------------

install: all
	mkdir -p $(BINDIR)
	cp $(TARGET) $(BINDIR)/$(TARGET)
	chmod 755 $(TARGET) $(BINDIR)/$(TARGET)

uninstall:
	rm -f $(BINDIR)/$(TARGET)

# ------------------------------------------------------------
# Cleaning
# ------------------------------------------------------------
clean:
	rm -f $(OBJ) $(TARGET) *.mod *.MOD *.smod *~

realclean: clean uninstall
