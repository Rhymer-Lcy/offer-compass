# Examples (synthetic)

Every file here is invented for demonstration and testing and is marked `synthetic: true`.

- `profile.yaml`: a fictional engineer's preferences.
- `offers/`: four contrasting offers (listed company with RSUs in USD; startup with options that
  declares the minimum contribution base; bank technology centre with an enterprise annuity;
  overseas fully remote contract paid in USD as service fees).
- `report/`: the output of

  ```bash
  offer-compass evaluate --profile examples/profile.yaml --offers examples/offers --out examples/report
  ```

  The test suite regenerates it and fails if the committed copy differs, so rerun the command
  above after any change that affects results.
