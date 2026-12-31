package wire

import "encoding/binary"

var be = binary.BigEndian

const (
	server  = 0xc0000201 // 192.0.2.1
	client  = 0xc0000202 // 192.0.2.2
	service = 9070
	fin     = 1
	syn     = 2
	rst     = 4
	psh     = 8
	ack     = 16
)

type segment struct {
	port     uint16
	seq, ack uint32
	flags    byte
	data     []byte
}

func checksum(buf []byte, sum uint32) uint16 {
	for len(buf) >= 2 {
		sum += uint32(be.Uint16(buf))
		buf = buf[2:]
	}
	if len(buf) > 0 {
		sum += uint32(buf[0]) << 8
	}
	for sum > 65535 {
		sum = (sum & 65535) + (sum >> 16)
	}
	return ^uint16(sum)
}

// The same pseudo-header sum applies in both directions.
func tcpSum(tcp []byte) uint16 {
	return checksum(tcp, (server>>16)+(server&65535)+(client>>16)+(client&65535)+6+uint32(len(tcp)))
}

func (s segment) packet() []byte {
	ip := make([]byte, 40+len(s.data))
	ip[0], ip[8], ip[9] = 0x45, 64, 6
	be.PutUint16(ip[2:], uint16(len(ip)))
	be.PutUint16(ip[6:], 0x4000)
	be.PutUint32(ip[12:], server)
	be.PutUint32(ip[16:], client)
	be.PutUint16(ip[10:], checksum(ip[:20], 0))
	tcp := ip[20:]
	be.PutUint16(tcp, service)
	be.PutUint16(tcp[2:], s.port)
	be.PutUint32(tcp[4:], s.seq)
	be.PutUint32(tcp[8:], s.ack)
	tcp[12], tcp[13] = 5<<4, s.flags
	be.PutUint16(tcp[14:], 1024)
	copy(tcp[20:], s.data)
	be.PutUint16(tcp[16:], tcpSum(tcp))
	return ip
}

func parse(ip []byte) (segment, bool) {
	if len(ip) < 40 || len(ip) > mtu || ip[0] != 0x45 || ip[9] != 6 ||
		int(be.Uint16(ip[2:])) != len(ip) || be.Uint16(ip[6:])&^0x4000 != 0 ||
		be.Uint32(ip[12:]) != client || be.Uint32(ip[16:]) != server ||
		checksum(ip[:20], 0) != 0 {
		return segment{}, false
	}
	tcp := ip[20:]
	h := int(tcp[12]>>4) * 4
	if h < 20 || h > len(tcp) || be.Uint16(tcp) == 0 ||
		be.Uint16(tcp[2:]) != service || tcpSum(tcp) != 0 {
		return segment{}, false
	}
	return segment{be.Uint16(tcp), be.Uint32(tcp[4:]), be.Uint32(tcp[8:]), tcp[13], tcp[h:]}, true
}
