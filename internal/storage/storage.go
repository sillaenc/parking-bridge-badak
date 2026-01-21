package storage

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

var (
	allowedMIME = map[string]string{
		"image/jpeg": ".jpg",
		"image/png":  ".png",
		"image/webp": ".webp",
	}
	kst = time.FixedZone("KST", 9*60*60)
)

// FileMeta describes a stored file.
type FileMeta struct {
	StoragePath string
	SHA256      string
	SizeBytes   int64
	MIMEType    string
	Ext         string
}

// Storage handles streaming file writes with path sharding and concurrency limits.
type Storage struct {
	baseDir  string
	tmpDir   string
	maxBytes int64
	sem      chan struct{}
}

// New creates a Storage instance and ensures base/tmp directories exist.
func New(baseDir, tmpDir string, maxBytes int64, maxConcurrent int) (*Storage, error) {
	if err := os.MkdirAll(baseDir, 0o755); err != nil {
		return nil, err
	}
	if err := os.MkdirAll(tmpDir, 0o755); err != nil {
		return nil, err
	}
	if maxConcurrent < 1 {
		maxConcurrent = 1
	}
	return &Storage{
		baseDir:  baseDir,
		tmpDir:   tmpDir,
		maxBytes: maxBytes,
		sem:      make(chan struct{}, maxConcurrent),
	}, nil
}

// Save streams an upload to disk with hashing and path sharding.
func (s *Storage) Save(ctx context.Context, deviceID string, r io.Reader) (FileMeta, error) {
	s.sem <- struct{}{}
	defer func() { <-s.sem }()

	var meta FileMeta
	br := bufio.NewReader(r)

	header, err := br.Peek(512)
	if err != nil && !errors.Is(err, io.EOF) {
		return meta, err
	}
	mime := http.DetectContentType(header)
	ext, ok := allowedMIME[mime]
	if !ok {
		return meta, fmt.Errorf("unsupported mime type: %s", mime)
	}

	tmpName, err := randomHex(16)
	if err != nil {
		return meta, err
	}
	tmpPath := filepath.Join(s.tmpDir, tmpName+".part")
	tmpFile, err := os.Create(tmpPath)
	if err != nil {
		return meta, err
	}

	hash := sha256.New()
	mw := io.MultiWriter(tmpFile, hash)

	limit := s.maxBytes + 1
	written, err := io.Copy(mw, io.LimitReader(br, limit))
	if err != nil {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath)
		return meta, err
	}
	if written > s.maxBytes {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath)
		return meta, fmt.Errorf("file exceeds limit %d bytes", s.maxBytes)
	}
	if err := tmpFile.Sync(); err != nil {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath)
		return meta, err
	}
	if err := tmpFile.Close(); err != nil {
		_ = os.Remove(tmpPath)
		return meta, err
	}

	sum := hex.EncodeToString(hash.Sum(nil))
	now := time.Now().In(kst)
	year, month, day := now.Date()
	shardA := sum[:2]
	shardB := sum[2:4]

	finalDir := filepath.Join(s.baseDir, deviceID,
		fmt.Sprintf("%04d", year),
		fmt.Sprintf("%02d", month),
		fmt.Sprintf("%02d", day),
		shardA,
		shardB,
	)
	if err := os.MkdirAll(finalDir, 0o755); err != nil {
		_ = os.Remove(tmpPath)
		return meta, err
	}

	finalName := sum + ext
	finalPath := filepath.Join(finalDir, finalName)
	if _, err := os.Stat(finalPath); err == nil {
		suffix, err := randomHex(4)
		if err != nil {
			_ = os.Remove(tmpPath)
			return meta, err
		}
		finalName = sum + "-" + suffix + ext
		finalPath = filepath.Join(finalDir, finalName)
	}

	if err := os.Rename(tmpPath, finalPath); err != nil {
		_ = os.Remove(tmpPath)
		return meta, err
	}

	meta = FileMeta{
		StoragePath: finalPath,
		SHA256:      sum,
		SizeBytes:   written,
		MIMEType:    mime,
		Ext:         ext,
	}
	return meta, nil
}

func randomHex(n int) (string, error) {
	buf := make([]byte, n)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}
