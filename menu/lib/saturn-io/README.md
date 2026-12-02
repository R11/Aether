# saturn-io (vendored)

NetLink modem I/O by R11 (Rudger), from saturn-libs `saturn-io/` at commit 060f2d3, MIT (LICENSE), unmodified.
Only what ONLINE.BIN needs: `src/net.c` (compile this one; it includes `src/at.c`) and its headers. Polled mode,
the library's default (`use_irq = false`), as switchboard's own menu uses it.
