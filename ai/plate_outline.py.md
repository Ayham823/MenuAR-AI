# Reviewed plate outline

Both upload validation and the research worker convert the operator's ordered polygon to pixels on the oriented photograph. The combined mask keeps the predicted food and the filled plate polygon. Coordinates are normalized so resizing the touch preview preserves the traced boundary.

Explicit reviewed targets use the traced region as the complete mask. The API accepts up to 16 separate polygons for separated components, such as fries next to a main dish. Every region must enclose a nonzero area. Unmarked pixels remain background in these reviewed modes.
