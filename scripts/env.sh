# Load with: source scripts/env.sh (Bash)
drs_project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export GUROBI_HOME="${GUROBI_HOME:-$drs_project_root/.deps/gurobi1303/linux64}"
export PATH="$GUROBI_HOME/bin:$drs_project_root/build/bin:$PATH"
export LD_LIBRARY_PATH="$GUROBI_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
if [[ -z "${GRB_LICENSE_FILE:-}" && -r "$drs_project_root/gurobi.lic" ]]; then
    export GRB_LICENSE_FILE="$drs_project_root/gurobi.lic"
fi
unset drs_project_root
