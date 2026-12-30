.PHONY: harden verify verify-gl fetch-ip check-ip
TAG ?= X2_$(shell date -u +%Y%m%d_%H%M%S)
harden:
	bash run_double_openframe_flow.sh harden "$(TAG)"

fetch-ip:
	python3 -B scripts/fetch_x2.py

check-ip:
	python3 -B scripts/fetch_x2.py --check

verify:
	bash run_double_openframe_flow.sh test

verify-gl:
	bash run_double_openframe_flow.sh gl "$(TAG)"

.PHONY: all setup enable-pdk verify-rtl list views check-views precheck run-precheck
all: harden
verify-rtl: verify
PDK_COMMIT ?= 0fe599b2afb6708d281543108caf8310912f54af
PDK_ROOT ?= $(HOME)/.ciel
export PDK_ROOT PDK_COMMIT
DW_OPENFRAME ?= $(abspath ../dw_openframe)
CF_PRECHECK ?= $(abspath ../cf-precheck)
KLAYOUT_PYMOD ?= /usr/lib/klayout/pymod
PDK_PATH ?= $(if $(wildcard $(PDK_ROOT)/sky130A/libs.tech),$(PDK_ROOT),$(PDK_ROOT)/ciel/sky130/versions/$(PDK_COMMIT))

setup: enable-pdk
enable-pdk:
	ciel enable $(PDK_COMMIT) --pdk-family sky130

list:
	@echo double_wide_openframe_project_wrapper

check-views:
	python3 -B scripts/restore_views.py --check

views:
	python3 -B scripts/restore_views.py

# Optional precheck against a separately installed Double-Wide harness and cf-precheck.
precheck run-precheck: views
	PYTHONPATH="$(KLAYOUT_PYMOD):$(CF_PRECHECK)/src:$$PYTHONPATH" python3 -m cf_precheck \
		-i "$(CURDIR)" -p "$(PDK_PATH)/sky130A" -c "$(DW_OPENFRAME)" \
		$(CHECKS) $(if $(SKIP_CHECKS),--skip-checks $(SKIP_CHECKS),)
