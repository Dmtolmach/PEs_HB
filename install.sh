#!/bin/bash

set -euo pipefail

#----------------------------------------------------------------
# Virtual environment
#----------------------------------------------------------------
VENV_NAME="PEs"

# check if there is an existing conda installation, install
# Miniforge otherwise : https://conda-forge.org/download/ (TODO)
if ! which conda >/dev/null; then
  echo "Error: Conda is not installed or available in PATH."
  echo "Install Miniforge first: https://conda-forge.org/download/"
  exit 1
fi

if ! conda env list | grep "${VENV_NAME}" > /dev/null; then
  echo "Creating ${VENV_NAME} conda environment..."
  conda env create -f environment.yml -n ${VENV_NAME}
else
  echo "Updating existing ${VENV_NAME} conda environment..."
  conda env update -n ${VENV_NAME} -f environment.yml --prune
fi

conda activate ${VENV_NAME}

# check which compiler is used in the conda env
if which mpif90 > /dev/null; then
  FC="$(which mpif90)"
elif which mpif77 > /dev/null; then
  FC="$(which mpif77)"
elif which mpifort > /dev/null; then
  FC="$(which mpifort)"
else
  echo "Error: No MPI Fortran compiler found in the conda environment"
  exit 1
fi

echo "Using Fortran compiler: $FC"

#-------------------------------------------------------------
# Sundials installation
#---------------------------------------------------------------
echo "Starting sundials installation..."

wget https://github.com/LLNL/sundials/releases/download/v2.7.0/sundials-2.7.0.tar.gz
tar xf sundials-2.7.0.tar.gz
cd sundials-2.7.0

# manual fix of a known bug in this version (up to 2.6.0)
sed -i 's/#define FKIN_SPFGMR[[:space:]]*fkinspgmr_/#define FKIN_SPFGMR fkinspfgmr_/' \
 src/kinsol/fcmix/fkinsol.h

if ! grep -q '^#define FKIN_SPFGMR fkinspfgmr_$' src/kinsol/fcmix/fkinsol.h; then
  echo "Error: Sundials patch was not applied correctly"
  exit 1
fi

mkdir build
cd build

cmake .. -DCMAKE_INSTALL_PREFIX=$CONDA_PREFIX \
-DMPI_ENABLE=ON \
-DCMAKE_Fortran_COMPILER="$FC" \
-DMPI_MPIF77="$FC" \
-DFCMIX_ENABLE=ON
make
make install

#------------------------------------------------------------
# PEs_HB installation
#-------------------------------------------------------
cd ../..
echo "Starting PEs_HB installation..."

make FF="$FC" \
     SUNDIALS_PREFIX="$CONDA_PREFIX" \
     PREFIX="$CONDA_PREFIX"

make install FF="$FC" \
             SUNDIALS_PREFIX="$CONDA_PREFIX" \
             PREFIX="$CONDA_PREFIX"

