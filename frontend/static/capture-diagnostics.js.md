# Local PNG diagnostics

Research Studio validates still, non-interlaced 8-bit grayscale, RGB, or alpha-channel PNGs in the browser. It verifies the chunk structure and checksums, bounds decompression to the scanline size, and reconstructs the pixel samples before computing SHA-256. A byte match identifies an exact file duplicate among up to 32 previously validated files in the current panel.

Luma is computed from the stored sample values with RGB coefficients 0.2126, 0.7152, and 0.0722. Alpha weights the mean and dark and bright shares. The non-opaque share uses the full pixel count. These exploratory pixel measurements do not estimate lighting quality, sharpness, or capture eligibility. The panel keeps the file bytes in browser memory for analysis and does not upload or persist them.
