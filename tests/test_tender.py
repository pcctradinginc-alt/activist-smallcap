from activist.discovery.tender import parse_final, parse_offer


def test_range_and_odd_lots():
    r = parse_offer("<p>offer to purchase up to 2,000,000 shares of its common stock at a price not greater than $15.50 nor less than $13.00 per share. "
                    "First, from holders of fewer than 100 shares (&quot;odd lots&quot;). The offer will expire at 5:00 P.M. on March 14, 2014.</p>")
    assert (r["low"], r["high"], r["odd"], r["prio"], r["common"]) == (13.0, 15.5, True, True, True) and str(r["expires"])[:10] == "2014-03-14"


def test_fixed_price_and_unknown():
    assert parse_offer("purchase shares of common stock at a purchase price of $9.25 per share")["low"] == 9.25
    assert parse_offer("no price here")["low"] is None


def test_final():
    assert parse_final("the Company accepted for purchase 1,234,567 shares at a purchase price of $14.25 per share")["final"] == 14.25
    assert parse_final("The Company terminated the tender offer")["terminated"]


def test_final_ignores_range_and_offer_terms():
    t = ("The Company offered to purchase up to 5,000,000 shares and purchased at a price of not greater than $31.00 nor less than $29.00. "
         "Based on the final count, the Company has accepted for purchase 86,000,000 shares at a purchase price of $29.00 per share.")
    assert parse_final(t)["final"] == 29.0
    assert parse_final("The Company will purchase shares validly tendered at the maximum purchase price of $31.00 per share")["final"] is None
