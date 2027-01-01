.PHONY: build test vm
build:
	sh runtime/build.sh build

test: build
	python3 check.py
	go test -buildvcs=false -count=1 ./...
	go vet -buildvcs=false ./...
	GOOS=netbsd GOARCH=amd64 go vet -buildvcs=false ./...

vm: test
	python3 -u trial.py

.PHONY: stock stock-vm
stock:
	sh stock/build.sh
	python3 stock_test.py
	go test -buildvcs=false -count=1 ./...
	go vet -buildvcs=false ./...
	GOOS=netbsd GOARCH=amd64 go vet -buildvcs=false ./...

stock-vm: stock
	python3 -u trial.py --stock

.PHONY: retire
retire: stock
	python3 -u retire.py

.PHONY: swap
swap: stock
	python3 swap_test.py
	python3 -u swap.py

.PHONY: swap-stream
swap-stream: test
	python3 -u swap.py --stream

.PHONY: preempt relay relay-warm replay
preempt: stock
	sh preempt/build.sh
	python3 preempt/test.py
	go test -tags relay -buildvcs=false -count=1 ./...
	go vet -tags relay -buildvcs=false ./...
	GOOS=netbsd GOARCH=amd64 go vet -tags relay -buildvcs=false ./...

relay: preempt
	python3 -u -m relay.run

relay-warm: preempt
	python3 -u -m relay.run --warm

replay:
	python3 -m relay.evidence --controls relay/results/*/

.PHONY: host-swap host-replay
host-replay:
	python3 -m host.verify host/results.json
	python3 -m host.verify host/results-117.json

host-swap:
	python3 host/wire_test.py
	python3 -u -m host.run --fault

.PHONY: check-continuity
check-continuity: replay host-replay
	python3 -m unittest relay.evidence_test
	python3 -m userspace.run --check userspace/run-a.log userspace/run-b.log
	python3 host/wire_test.py

.PHONY: check-capstone check-all capstone bare
check-capstone: check-retirecpu check-rejoin check-autonomous check-reclaim
	python3 -m native.reference --check
	python3 -m flight.verify flight/results flight/ungated
	python3 -m unittest flight.verify_test
	python3 -m bridge.verify bridge/results/*.json
	python3 -m capstone.verify capstone/results
	python3 -m capstone.verify capstone/repeat
	python3 -m capstone.verify --payload capstone/payload
	python3 -m bare.run --check bare/results
	python3 -m bare.matrix --check bare/results/matrix.json
	python3 -m demo.verify

check-all: check-continuity check-capstone check-quorum

# Each live capture requires a fresh directory. Override RUN on repeat runs.
RUN ?= build
capstone:
	python3 -u -m capstone.run --payload --save "$(RUN)/capstone"

bare:
	python3 -u -m bare.run --save "$(RUN)/bare"

.PHONY: check-retirecpu retirecpu
check-retirecpu:
	python3 -m unittest witness.retirecpu_test
	python3 -m retirecpu.archive
	python3 -m retirecpu.session

retirecpu:
	python3 -u -m retirecpu.run --native --tcp -o "$(RUN)/cpu.json"

.PHONY: check-rejoin rejoin
check-rejoin:
	python3 -m rejoin.archive

rejoin:
	python3 -um rejoin.run -o "$(RUN)/rejoin.json"

.PHONY: check-autonomous autonomous
check-autonomous:
	python3 -m autonomous.archive

autonomous:
	python3 -um autonomous.run -o "$(RUN)/autonomous.json"

.PHONY: check-reclaim reclaim
check-reclaim:
	python3 -m unittest reclaim.test_memory
	python3 -m reclaim.archive

reclaim:
	python3 -um reclaim.run -o "$(RUN)/reclaim.json"

.PHONY: check-quorum
check-quorum:
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	gcc -std=c11 -O2 -Wall -Wextra -Werror quorum/test.c -o "$$tmp/test"; "$$tmp/test"
	python3 -m quorum.verify

.PHONY: check-fence
check-fence:
	python3 -m fence.verify

.PHONY: iso check-iso
iso:
	sh boot/build.sh

check-iso: iso
	python3 -m boot.test

.PHONY: check-repeat repeat-vm
check-repeat:
	sh repeat/check.sh

repeat-vm:
	sh repeat/run.sh "$(RUN)/repeat"

.PHONY: check-pending
check-pending:
	@set -eu; tmp=$$(mktemp); trap 'rm -f "$$tmp"' EXIT; \
	sh pending/run.sh > "$$tmp"; \
	cmp pending/results.csv "$$tmp"; \
	echo "begin data"; cat "$$tmp"; echo "end data"

.PHONY: check-recovery
check-recovery:
	@set -eu; tmp=$$(mktemp); trap 'rm -f "$$tmp"' EXIT; \
	sh recovery/run.sh > "$$tmp"; \
	cmp recovery/results.csv "$$tmp"; \
	echo "Recovery matched all 146 archived traces"

.PHONY: check-equivalence
check-equivalence:
	sh equivalence/check.sh

.PHONY: check-minimal-tcp
check-minimal-tcp:
	sh minimal-tcp/check.sh

.PHONY: check-exchange
check-exchange:
	@set -eu; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	sh exchange/run.sh "$$tmp/run.csv"; \
	cmp exchange/results.csv "$$tmp/run.csv"; \
	echo "Matched the 101 archived reports"
