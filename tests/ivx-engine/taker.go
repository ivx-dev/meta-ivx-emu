// Reads a public key and a certificate request as the update server and our tools do. Exit 0: both taken.
package main

import (
	"crypto/ecdsa"
	"crypto/x509"
	"encoding/pem"
	"fmt"
	"os"
)

func main() {
	failed := false
	for _, file := range os.Args[1:] {
		text, err := os.ReadFile(file)
		var block *pem.Block
		if err == nil {
			block, _ = pem.Decode(text)
		}
		var key any
		switch {
		case block == nil:
			err = fmt.Errorf("no PEM in it")
		case block.Type == "CERTIFICATE REQUEST":
			var request *x509.CertificateRequest
			if request, err = x509.ParseCertificateRequest(block.Bytes); err == nil {
				err, key = request.CheckSignature(), request.PublicKey
			}
		default:
			key, err = x509.ParsePKIXPublicKey(block.Bytes)
		}
		if ec, is := key.(*ecdsa.PublicKey); err == nil && (!is || ec.Curve.Params().Name != "P-256") {
			err = fmt.Errorf("not a P-256 key")
		}
		if err != nil {
			fmt.Println("refused:", err)
			failed = true
		} else {
			fmt.Println("taken")
		}
	}
	if failed {
		os.Exit(1)
	}
}
