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
