# Power BI in the browser

Use **`dashboard/promo_scorecard.xlsx`** only: one file, one table called `Promo`. (The files in `dashboard/data/` are a full star schema for Power BI Desktop on Windows. Ignore them here.)

Button names can differ a little between versions.

## Part 1. Upload
1. Left menu: **Create**. Click the **Excel** card.
2. Choose **Upload file**, not "Link to file". Browse to `promo_scorecard.xlsx`. Sign in if asked, leave every other box alone.
3. Click **Next**. Tick **Promo** only, once. Click **Create** and save it as `Promo scorecard`.

## Part 2. Formulas
Open the data (semantic model) for editing, click the `Promo` table, then **New measure**. Paste one line at a time:
```dax
Lift % = DIVIDE ( SUM ( Promo[Extra units] ), SUM ( Promo[Normal units] ) )
```
```dax
Hidden costs = MIN ( 0, SUM ( Promo[Dip value] ) ) + SUM ( Promo[Sister value] )
```
```dax
Net revenue = SUM ( Promo[Extra revenue] ) + [Hidden costs]
```
```dax
Break-even margin = 1 - DIVIDE ( [Net revenue], SUM ( Promo[Extra value] ) + [Hidden costs] )
```
Then click **New column** (not measure), so the discounts sort in the right order:
```dax
Discount band = SWITCH ( Promo[Discount], "0-5%", "1. 0-5%", "5-15%", "2. 5-15%", "15-25%", "3. 15-25%", "25%+", "4. 25%+", Promo[Discount] )
```
Set `Lift %` and `Break-even margin` to percentage format.

## Part 3. The page
| Visual | Put in it |
|---|---|
| Bar chart | `Promotion`, `Lift %` |
| Bar chart | `Promotion`, `Break-even margin` |
| Matrix | rows `Promotion`, columns `Discount band`, values `Break-even margin` |
| Slicers | `Category`, `Store type` |

Filter the whole page: `Week type` is `Promoted`.

## Check it
With no slicer selected, you should see:

| Promotion | Lift % | Break-even margin |
|---|---|---|
| Feature + display | 335% | 40% |
| Feature only | 180% | 43% |
| Display only | 116% | 40% |
| Price cut only | 35% | 73% |
