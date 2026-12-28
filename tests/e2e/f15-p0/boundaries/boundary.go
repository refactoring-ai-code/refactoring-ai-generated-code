package main

// #cgo LDFLAGS: -L${SRCDIR} -lboundary -lstdc++ -lz
// int genesis_enabled(int);
import "C"
import (
    "encoding/json"
    "fmt"
    "net"
    "net/http"
    "os"
    "strconv"
)

func main() {
    if len(os.Args) == 1 {
        for _, n := range []int{0, 1} {
            if int(C.genesis_enabled(C.int(n))) != n { panic("wrong ABI result") }
        }
        fmt.Println("PASS Go/C++ bool semantics via C ABI")
        return
    }
    listener, err := net.Listen("tcp4", "127.0.0.1:0")
    if err != nil { panic(err) }
    fmt.Println(listener.Addr())
    http.HandleFunc("/score", func(w http.ResponseWriter, r *http.Request) {
        n, err := strconv.Atoi(r.URL.Query().Get("value"))
        if err != nil { http.Error(w, "bad value", 400); return }
        w.Header().Set("Content-Type", "application/json")
        var value any = Normalize(n)
        if r.URL.Query().Has("wrong") { value = "invalid" }
        json.NewEncoder(w).Encode(map[string]any{"score": value})
    })
    panic(http.Serve(listener, nil))
}
