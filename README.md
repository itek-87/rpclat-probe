# rpclat-probe

A small JSON-RPC probe that reads endpoint URLs from a text file, samples each endpoint, and reports median latency plus latest block age.

```sh
python -m rpclat endpoints.txt --samples 5
```

Each non-empty line in `endpoints.txt` is one HTTP JSON-RPC URL.
Results are printed as a plain table. The code uses only the Python standard library, so there is nothing to install.
