module github.com/freecomputation/theseus

go 1.23

require (
	github.com/freecomputation/theseus-ccm v0.0.0
	github.com/freecomputation/theseus-csm v0.0.0
	github.com/freecomputation/theseus-csm/integration v0.0.0
)

replace github.com/freecomputation/theseus-ccm => ../theseus-ccm

replace github.com/freecomputation/theseus-csm => ../theseus-csm

replace github.com/freecomputation/theseus-csm/integration => ../theseus-csm/integration
