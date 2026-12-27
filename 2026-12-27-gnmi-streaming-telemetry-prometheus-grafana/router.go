// Read-only OpenConfig subset for the two Linux data ports.
package main

import (
	"context"
	pb "github.com/openconfig/gnmi/proto/gnmi"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
	"log"
	"net"
	"os"
	"strconv"
	"strings"
	"time"
)

type router struct{ pb.UnimplementedGNMIServer }

func (router) Capabilities(context.Context, *pb.CapabilityRequest) (*pb.CapabilityResponse, error) {
	return &pb.CapabilityResponse{GNMIVersion: "0.10.0", SupportedModels: []*pb.ModelData{{Name: "openconfig-interfaces", Organization: "OpenConfig"}}, SupportedEncodings: []pb.Encoding{pb.Encoding_PROTO}}, nil
}

var fields = map[string]string{"in-octets": "rx_bytes", "out-octets": "tx_bytes", "in-pkts": "rx_packets", "out-pkts": "tx_packets", "in-errors": "rx_errors", "out-errors": "tx_errors", "in-discards": "rx_dropped", "out-discards": "tx_dropped"}

func sample(paths []*pb.Path) (*pb.Notification, error) {
	n := &pb.Notification{Timestamp: time.Now().UnixNano()}
	for _, p := range paths {
		e := p.GetElem()
		if len(e) < 3 || e[0].Name != "interfaces" || e[1].Name != "interface" || e[2].Name != "state" || p.Origin != "" && p.Origin != "openconfig" {
			return nil, status.Error(codes.InvalidArgument, "expected interfaces/interface/state")
		}
		before := len(n.Update)
		for _, port := range []string{"edge", "core"} {
			key := e[1].Key["name"]
			if key != "" && key != "*" && key != port {
				continue
			}
			base := "/sys/class/net/" + port + "/"
			add := func(val *pb.TypedValue, tail ...string) {
				path := &pb.Path{Elem: []*pb.PathElem{{Name: "interfaces"}, {Name: "interface", Key: map[string]string{"name": port}}, {Name: "state"}}}
				for _, s := range tail {
					path.Elem = append(path.Elem, &pb.PathElem{Name: s})
				}
				n.Update = append(n.Update, &pb.Update{Path: path, Val: val})
			}
			if len(e) == 3 || len(e) == 4 && e[3].Name == "oper-status" {
				b, err := os.ReadFile(base + "operstate")
				if err != nil {
					return nil, err
				}
				add(&pb.TypedValue{Value: &pb.TypedValue_StringVal{StringVal: strings.ToUpper(strings.TrimSpace(string(b)))}}, "oper-status")
			}
			if len(e) == 3 || e[3].Name == "counters" {
				for leaf, file := range fields {
					if len(e) > 5 || len(e) == 5 && e[4].Name != leaf {
						continue
					}
					b, err := os.ReadFile(base + "statistics/" + file)
					if err != nil {
						return nil, err
					}
					x, err := strconv.ParseUint(strings.TrimSpace(string(b)), 10, 64)
					if err != nil {
						return nil, err
					}
					add(&pb.TypedValue{Value: &pb.TypedValue_UintVal{UintVal: x}}, "counters", leaf)
				}
			}
		}
		if len(n.Update) == before {
			return nil, status.Error(codes.NotFound, "no matching interface or state leaf")
		}
	}
	return n, nil
}
func (router) Get(_ context.Context, r *pb.GetRequest) (*pb.GetResponse, error) {
	n, err := sample(r.Path)
	if err != nil {
		return nil, err
	}
	return &pb.GetResponse{Notification: []*pb.Notification{n}}, nil
}
func (router) Subscribe(s pb.GNMI_SubscribeServer) error {
	req, err := s.Recv()
	if err != nil {
		return err
	}
	list := req.GetSubscribe()
	if list == nil || list.Mode != pb.SubscriptionList_STREAM || len(list.Subscription) == 0 {
		return status.Error(codes.Unimplemented, "STREAM only")
	}
	var paths []*pb.Path
	interval := list.Subscription[0].SampleInterval
	for _, sub := range list.Subscription {
		if sub.Mode != pb.SubscriptionMode_SAMPLE || sub.SampleInterval != interval || interval < 1e9 {
			return status.Error(codes.InvalidArgument, "use SAMPLE at a common interval >= 1s")
		}
		paths = append(paths, sub.Path)
	}
	tick := time.NewTicker(time.Duration(interval))
	defer tick.Stop()
	for first := true; ; first = false {
		n, err := sample(paths)
		if err != nil {
			return err
		}
		if err = s.Send(&pb.SubscribeResponse{Response: &pb.SubscribeResponse_Update{Update: n}}); err != nil {
			return err
		}
		if first {
			if err = s.Send(&pb.SubscribeResponse{Response: &pb.SubscribeResponse_SyncResponse{SyncResponse: true}}); err != nil {
				return err
			}
		}
		select {
		case <-s.Context().Done():
			return s.Context().Err()
		case <-tick.C:
		}
	}
}
func main() {
	l, err := net.Listen("tcp", os.Args[1]+":57400")
	if err != nil {
		log.Fatal(err)
	}
	server := grpc.NewServer()
	pb.RegisterGNMIServer(server, router{})
	log.Println("gNMI listening on", l.Addr())
	log.Fatal(server.Serve(l))
}
