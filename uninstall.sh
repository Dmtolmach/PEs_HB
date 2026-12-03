#!/bin/bash

# Script to reset the whole setup to its initial state before
# installation

set -euo pipefail

# env, dir and filename variables
VENV_NAME="PEs"
# make sure that the uninstallation happens in the repository folder
MAIN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SUNDIALS_VERSION="2.7.0"
SUNDIALS_SRC_DIR="${MAIN_DIR%/*}/sundials/sundials-${SUNDIALS_VERSION}"

echo "Uninstalling PEs_HB..."

# double check that the user wants to proceed
read -rp "Remove PEs_HB compiled files and Conda environment? [y/N] " answer
if [[ ! "$answer" =~ ^[Yy]$ ]]; then
  echo "Uninstallation cancelled"
  exit 0
fi

cd $MAIN_DIR

# Remove PEs_HB compiled files
echo "Cleaning compiled files..."
eval "$(conda shell.bash hook)"
conda activate $VENV_NAME
make realclean PREFIX="$CONDA_PREFIX"

# Remove sundials
echo "Cleaning sundials build directory..."
rm -rf ${SUNDIALS_SRC_DIR}/build

# Remove conda environment
echo "Cleaning conda environment..."
# check the venv is not activated
conda deactivate
conda remove env -n ${VENV_NAME} --all

echo "Uninstallation completed"
