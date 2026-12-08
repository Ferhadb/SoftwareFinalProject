def test_expense_amount_with_eleven_integer_digits(make_user, make_expense):
    make_expense(make_user(), amount="10000000000.00")
