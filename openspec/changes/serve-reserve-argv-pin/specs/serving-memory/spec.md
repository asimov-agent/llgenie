# Serving Memory Specification

## ADDED Requirements

### Requirement: The reserve is visible in the launched argv

The serving path SHALL show the memory reserve in the argv it gives `llama-server`, and
the end-to-end launch test SHALL assert it - so a reserve that is correct only inside
the helper cannot pass the suite.

#### Scenario: A card smaller than the floor offloads nothing

- **GIVEN** a 2 GiB card (`LLAMA_RAM_BYTES`) and a 5.93 GB, 65-layer Prism packing on disk
- **WHEN** `llgenie_serve.main` builds the `llama-server` argv through the real launch path
- **THEN** the argv carries `-ngl 0`
- **AND** the reserve that produced it is `reserve_bytes(2 GiB) == OS_OVERHEAD`
- **Test:** tests/test_llgenie_serve.py::test_a_card_below_the_reserve_offloads_no_layers_in_the_argv
