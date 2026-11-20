# Uniform and adaptive sampling

`AdaptiveSampler` receives a fixed list of training sample categories and a random seed. `uniform` draws individual points uniformly. `faar` gives each category equal adaptive probability mass and distributes that mass by exponentially smoothed losses inside the category. `faar_no_balance` distributes the adaptive mass by loss over the whole pool. Both adaptive modes mix this distribution with uniform exploration, which keeps every sample reachable. All modes draw with replacement.

`observe` accepts nonnegative losses from the current training batch. Repeated indices in one batch are averaged before updating the exponential moving average. No validation input is used by the sampler. The positive difficulty floor prevents zero probabilities inside the adaptive component.

`state_dict` and `load_state_dict` preserve the random generator, sample statistics and policy identity. The caller must also verify the input manifest or data digest so that an unchanged label sequence cannot stand in for a changed sample ordering. The module uses only the Python standard library. Run its regression tests with `python -m unittest discover -s tests/unit -p test_faar_sampling.py -v`.
