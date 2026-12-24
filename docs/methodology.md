# How it works, and how to defend it

| Step | In one sentence | The question you'll get | Your answer |
|---|---|---|---|
| Baseline | Average sales in nearby normal weeks, same store and product | "What about seasonality?" | The window is only 8 weeks either side, and step 4 removes chain-wide shocks altogether. |
| After-promotion dip | Sales against baseline in the 4 weeks after | "Do shoppers just stock up?" | I looked for it and found no dip in these 4 weeks: sales stayed 1-6% above baseline. Stocking up over a longer period, or on other brands, would not show here. |
| Sister products | Do the brand's other products fall more in stores running the promotion? | "How do you know it's not a bad week?" | It compares stores within the same week. I use one rate for all categories (0.05 units lost per extra unit), because the separate ones are too uncertain, frozen pizza above all. |
| Break-even margin | The gross margin at which extra volume pays for the discount | "Is it profitable?" | The data has no costs, so I show what margin would be needed. |
| Difference-in-differences | Promoted stores against unpromoted stores, same product and week | "Is that causal?" | It is stronger than a before/after comparison, if both groups moved together beforehand, and they did. But most promotions run in nearly all stores at once, so only 18 comparisons exist for feature + display and 31 for feature only. It backs up the direction and rough size, not the exact figure. |

## Were the methods tested?
Yes. `tests/` runs them on simulated sales where the true answer is set in advance. They recover the elasticities, the dip, the lift and the cannibalisation rate. Intervals for cannibalisation were slightly too narrow in seven simulated datasets, so rates below about 0.02 units per extra unit shouldn't be read as real.

## Limits
- No product costs, display fees or supplier funding, so no true profit.
- US stores and US dollars, 2009-2012. The method transfers to France, the numbers don't.
- Weeks with zero sales may be missing from the source, which would make slow sellers look steadier than they are.
- Products promoted almost constantly have no normal weeks, so they get no baseline. The main version covers 44% of promoted weeks. Looser rules cover 71% and give nearly the same answers (notebook 05).
- Deep and shallow discounts were not assigned at random, so part of the difference between them may come from which products got them.
- dunnhumby warns of outliers (under 0.5% of rows). They were kept: they are real purchases, and a median baseline gives the same ranking.
- Stores choose what to promote. The before-period check reduces this problem but can't rule it out.
- Sister products means the same manufacturer and category within this dataset, not its full range.
