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
