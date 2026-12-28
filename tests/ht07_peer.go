// Offline HTTP policy peer. Standard library only.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strings"
	"sync/atomic"
	"time"
)

type shortWriter struct {
	data []byte
}

func (w *shortWriter) Write(p []byte) (int, error) {
	if len(w.data) >= 4 {
		return 0, io.ErrClosedPipe
	}
	n := min(2, len(p))
	w.data = append(w.data, p[:n]...)
	return n, nil
}

func check(ok bool, msg string) {
	if !ok {
		panic(msg)
	}
}

func main() {
	a, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	b, err := net.Listen("tcp4", "127.0.0.2:0")
	if err != nil {
		panic(err)
	}
	var cancelled atomic.Int64
	mux := http.NewServeMux()
	mux.HandleFunc("/redirect", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "http://"+b.Addr().String()+"/sink", http.StatusFound)
	})
	mux.HandleFunc("/sink", func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "" || r.Header.Get("Cookie") != "" {
			http.Error(w, "credentials leaked", http.StatusBadRequest)
			return
		}
		_, _ = io.WriteString(w, "clean")
	})
	mux.HandleFunc("/loop", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/loop", http.StatusFound)
	})
	mux.HandleFunc("/trailers", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Trailer", "X-Check")
		w.WriteHeader(http.StatusOK)
		_, _ = io.WriteString(w, "payload")
		w.Header().Set("X-Check", "complete")
	})
	mux.HandleFunc("/stream", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", "2")
		_, _ = io.WriteString(w, "x")
		w.(http.Flusher).Flush()
		<-r.Context().Done()
		cancelled.Add(1)
	})
	mux.HandleFunc("/cancel-count", func(w http.ResponseWriter, r *http.Request) {
		_, _ = fmt.Fprint(w, cancelled.Load())
	})
	sa, sb := &http.Server{Handler: mux}, &http.Server{Handler: mux}
	go sa.Serve(a)
	go sb.Serve(b)
	if len(os.Args) > 1 && os.Args[1] == "serve" {
		_ = json.NewEncoder(os.Stdout).Encode(map[string]string{"a": a.Addr().String(), "b": b.Addr().String()})
		select {}
	}
	defer sa.Close()
	defer sb.Close()
	base := "http://" + a.Addr().String()
	client := &http.Client{Timeout: 5 * time.Second}
	req, _ := http.NewRequest("GET", base+"/redirect", nil)
	req.Header.Set("Authorization", "Bearer fixture")
	req.Header.Set("Cookie", "session=fixture")
	res, err := client.Do(req)
	if err != nil {
		panic(err)
	}
	body, err := io.ReadAll(res.Body)
	res.Body.Close()
	check(err == nil && res.StatusCode == 200 && string(body) == "clean", "cross-origin credentials")
	hops := 0
	client.CheckRedirect = func(_ *http.Request, _ []*http.Request) error {
		hops++
		if hops > 2 {
			return errors.New("redirect limit")
		}
		return nil
	}
	res, err = client.Get(base + "/loop")
	check(err != nil && hops == 3, "redirect loop bound")
	if res != nil {
		res.Body.Close()
	}
	res, err = client.Get(base + "/trailers")
	if err != nil {
		panic(err)
	}
	body, err = io.ReadAll(res.Body)
	res.Body.Close()
	check(err == nil && string(body) == "payload" && res.Trailer.Get("X-Check") == "complete", "trailer")
	ctx, cancel := context.WithCancel(context.Background())
	req, _ = http.NewRequestWithContext(ctx, "GET", base+"/stream", nil)
	res, err = client.Do(req)
	if err != nil {
		panic(err)
	}
	buf := make([]byte, 1)
	_, err = io.ReadFull(res.Body, buf)
	check(err == nil && string(buf) == "x", "stream prefix")
	cancel()
	_, err = res.Body.Read(buf)
	res.Body.Close()
	check(err != nil, "cancelled body read")
	w := &shortWriter{}
	data := []byte("abcdef")
	for len(data) > 0 {
		n, err := w.Write(data)
		data = data[n:]
		if err != nil {
			break
		}
	}
	check(string(w.data) == "abcd" && strings.EqualFold(string(data), "ef"), "partial write progress")
	fmt.Println("PASS Go redirects, cancellation, trailers and partial writes")
}
