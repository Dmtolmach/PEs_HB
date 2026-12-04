#!/bin/bash

# Script to install the setup needed for PEs_HB repository

set -euo pipefail

# env, dir and filename variables
VENV_NAME="PEs"
# make sure that the installation happens in the repository folder
MAIN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="${MAIN_DIR}/install.log"
SUNDIALS_ROOT="${MAIN_DIR%/*}/sundials"
SUNDIALS_VERSION="2.7.0"

cd $MAIN_DIR

#----------------------------------------------------------------
# Conda environment
#---------------------------------------------------------------- 
# check if there is an existing conda installation, install
# Miniforge otherwise : https://conda-forge.org/download/ (TODO)
if ! which conda > /dev/null; then
  echo "Error: Conda is not installed or available in PATH."
  echo "Install Miniforge first: https://conda-forge.org/download/"
  exit 1
fi

if ! conda env list | grep -Eq "^[[:space:]]*${VENV_NAME}[[:space:]]"; then
  echo "Creating ${VENV_NAME} conda environment..."
  conda env create -f environment.yml -n ${VENV_NAME} &> ${LOG_FILE}
else
  echo "Updating existing ${VENV_NAME} conda environment..."
  conda env update -n ${VENV_NAME} -f environment.yml --prune &> ${LOG_FILE}
fi
eval "$(conda shell.bash hook)"
conda activate ${VENV_NAME}

# check which compiler is used in the conda env
FC=""
for compiler in mpif90 mpifort mpi77; do
  if [[ -x "${CONDA_PREFIX}/bin/$compiler" ]]; then
    FC="${CONDA_PREFIX}/bin/$compiler"
    break
  fi
done

if [[ -z "$FC" ]]; then
  echo "Error: No MPI Fortran compiler found in the conda environment"
  exit 1
fi

echo "Using Fortran compiler: $FC"

#-------------------------------------------------------------
# Sundials installation
#---------------------------------------------------------------
echo "Starting sundials installation..."

SUNDIALS_SRC_DIR="${SUNDIALS_ROOT}/sundials-${SUNDIALS_VERSION}" 
mkdir -p $SUNDIALS_ROOT 

if [[ ! -d $SUNDIALS_SRC_DIR ]]; then
  wget -P $SUNDIALS_ROOT https://github.com/LLNL/sundials/releases/download/v${SUNDIALS_VERSION}/sundials-${SUNDIALS_VERSION}.tar.gz &>> ${LOG_FILE}
  tar -xf $SUNDIALS_ROOT/sundials-${SUNDIALS_VERSION}.tar.gz \
       -C $SUNDIALS_ROOT &>> ${LOG_FILE}

  if [[ $SUNDIALS_VERSION = 2\.[5-7]* ]]; then
    # manual fix of a known bug in these versions
    sed -i 's/#define FKIN_SPFGMR[[:space:]]*fkinspgmr_/#define FKIN_SPFGMR fkinspfgmr_/' ${SUNDIALS_SRC_DIR}/src/kinsol/fcmix/fkinsol.h
    # check there is no bug anymore
    if ! grep -q '^#define FKIN_SPFGMR fkinspfgmr_$' ${SUNDIALS_SRC_DIR}/src/kinsol/fcmix/fkinsol.h; then
      echo "Error: Sundials patch was not applied correctly"
      exit 1
    fi
  fi
fi

cd $SUNDIALS_SRC_DIR
mkdir -p build
cd build

cmake .. -DCMAKE_INSTALL_PREFIX=$CONDA_PREFIX \
         -DMPI_ENABLE=ON \
         -DCMAKE_Fortran_COMPILER="$FC" \
         -DMPI_MPIF77="$FC" \
         -DFCMIX_ENABLE=ON  &>> ${LOG_FILE}
make &>> ${LOG_FILE}
make install &>> ${LOG_FILE}

#------------------------------------------------------------
# PEs_HB installation
#-------------------------------------------------------
cd $MAIN_DIR
echo "Starting PEs_HB installation..."

make FF="$FC" \
     SUNDIALS_PREFIX="$CONDA_PREFIX" \
     PREFIX="$CONDA_PREFIX" &>> ${LOG_FILE}

make install FF="$FC" \
             SUNDIALS_PREFIX="$CONDA_PREFIX" \
             PREFIX="$CONDA_PREFIX" &>> ${LOG_FILE}

# clean the repository (the executable is in the conda env)
make clean &>> ${LOG_FILE}

echo "Installation complete!"

