# PEs_HB code

## Prerrequisites

You need a working conda installation to manage the dependencies.
Install Miniforge if you do not have one, following the instructions 
[here](https://conda-forge.org/download/).
(we can add this into the install file too)

## Installation

To start using this repository, clone it in your chosen directory
and run the installation script:
```bash
git clone https://github.com/gabrieldbs/PEs_HB.git
cd PEs_HB
bash install.sh
```
This script generates (or updates) a conda environment named `PEs`, 
which includes all the dependencies as well as the executable 
`PEs-HB`.

## Running PEs-HB

You only need to activate the conda environment to access and run
the executable `PEs-HB`, no matter the directory:
```
conda activate PEs
PEs-HB
```
Note that the executable reads the input file from the directory 
it runs in.

## Uninstall
To remove the complete setup (executable, build libraries and 
environment), go to PEs_HB directory and run:
```
bash uninstall.sh
```
This file will ask if you want to proceed with the removal of the 
executable/libraries and the conda environment, in separate instances.

## Attribution

(citing instructions here)
