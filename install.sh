#!/bin/bash

# Virtual environment
# TODO: check if there is an existing conda installation, install
#       Miniforge otherwise : https://conda-forge.org/download/
conda env create -f environment.yml -n PEs
conda activate PEs

# Install sundials
wget https://github.com/LLNL/sundials/releases/download/v2.7.0/sundials-2.7.0.tar.gz
tar xf sundials-2.7.0.tar.gz
cd sundials-2.7.0

# manual fix of a known bug in this version (up to 2.6.0)
sed -i 's/#define FKIN_SPFGMR[[:space:]]*fkinspgmr_/#define FKIN_SPFGMR fkinspfgmr_/' \
 src/kinsol/fcmix/fkinsol.h

mkdir build
cd build

cmake .. -DCMAKE_INSTALL_PREFIX=$CONDA_PREFIX \
-DMPI_ENABLE=ON \
-DCMAKE_Fortran_COMPILER="$CONDA_PREFIX/bin/mpif90" \
-DMPI_MPIF77="$CONDA_PREFIX/bin/mpif90" \
-DFCMIX_ENABLE=ON
make
make install

# Install PEs_HB
cd ../..
# path_lib=$(find $CONDA_PREFIX -name "librt.so.1")
make
make install

