import unittest

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.schemas.classification import ClassificationCategory
from app.schemas.column_profile import ColumnProfile
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.policy_loader import load_policy_pack


class ClassificationAgentTests(unittest.TestCase):
    def test_expected_northwind_classifications(self):
        policy = load_policy_pack()
        profiles = apply_deterministic_signals(
            [
                self.profile("Orders", "OrderID", is_primary_key=True),
                self.profile("Products", "ProductID", is_primary_key=True),
                self.profile("Categories", "CategoryID", is_primary_key=True),
                self.profile("Employees", "FirstName", samples=["Nancy"]),
                self.profile("Employees", "LastName", samples=["Davolio"]),
                self.profile("Employees", "HomePhone", samples=["(206) 555-9857"]),
                self.profile("Employees", "BirthDate", data_type="date", samples=["1948-12-08"]),
                self.profile("Employees", "Address", samples=["507 - 20th Ave. E."]),
                self.profile("Employees", "Photo", data_type="bytea", samples=["<binary>"]),
                self.profile("Employees", "Notes", samples=["Education includes a BA."]),
                self.profile("Customers", "ContactName", samples=["Maria Anders"]),
                self.profile("Customers", "Phone", samples=["030-0074321"]),
                self.profile("Orders", "ShipAddress", samples=["Obere Str. 57"]),
                self.profile("Products", "ProductName", samples=["Chai"]),
                self.profile("Categories", "CategoryName", samples=["Beverages"]),
                self.profile("Categories", "Description", data_type="text", samples=["Soft drinks, coffees, teas"]),
                self.profile("Categories", "Picture", data_type="bytea", samples=["b''"]),
                self.profile("Order Details", "UnitPrice", data_type="numeric", samples=[18.0]),
                self.profile("Customers", "CompanyName", samples=["Around the Horn"]),
                self.profile("Customer", "ActiveBool", data_type="boolean", samples=[True]),
                self.profile("Customer", "LastUpdate", data_type="timestamp without time zone", samples=["2026-05-03 07:35:45"]),
                self.profile("Film", "Rating", samples=["PG", "PG-13"]),
                self.profile("Country", "Country", samples=["Saudi Arabia", "United States"]),
            ],
            policy,
        )

        results, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)
        categories = {result.identifier: result.category for result in results}
        review_flags = {result.identifier: result.requires_human_review for result in results}

        self.assertEqual(categories["Orders.OrderID"], ClassificationCategory.BUSINESS_IDENTIFIER)
        self.assertEqual(categories["Products.ProductID"], ClassificationCategory.BUSINESS_IDENTIFIER)
        self.assertEqual(categories["Categories.CategoryID"], ClassificationCategory.BUSINESS_IDENTIFIER)
        self.assertEqual(categories["Employees.FirstName"], ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertEqual(categories["Employees.LastName"], ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertEqual(categories["Employees.HomePhone"], ClassificationCategory.CONTACT_DATA)
        self.assertEqual(categories["Employees.BirthDate"], ClassificationCategory.DATE_RELATED_PERSONAL_DATA)
        self.assertEqual(categories["Employees.Address"], ClassificationCategory.ADDRESS_LOCATION_DATA)
        self.assertEqual(categories["Employees.Photo"], ClassificationCategory.IMAGE_OR_PHOTO_DATA)
        self.assertEqual(categories["Employees.Notes"], ClassificationCategory.FREE_TEXT_RISK)
        self.assertEqual(categories["Customers.ContactName"], ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertEqual(categories["Customers.Phone"], ClassificationCategory.CONTACT_DATA)
        self.assertEqual(categories["Orders.ShipAddress"], ClassificationCategory.ADDRESS_LOCATION_DATA)
        self.assertEqual(categories["Products.ProductName"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Categories.CategoryName"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Categories.Description"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Categories.Picture"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Order Details.UnitPrice"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Customers.CompanyName"], ClassificationCategory.BUSINESS_IDENTIFIER)
        self.assertEqual(categories["Customer.ActiveBool"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Customer.LastUpdate"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Film.Rating"], ClassificationCategory.NON_PERSONAL)
        self.assertEqual(categories["Country.Country"], ClassificationCategory.NON_PERSONAL)
        self.assertFalse(review_flags["Categories.Description"])
        self.assertFalse(review_flags["Order Details.UnitPrice"])
        self.assertFalse(review_flags["Orders.OrderID"])
        self.assertFalse(review_flags["Customer.ActiveBool"])
        self.assertFalse(review_flags["Customer.LastUpdate"])
        self.assertFalse(review_flags["Film.Rating"])
        self.assertIn(
            "sample_values",
            next(result for result in results if result.identifier == "Employees.HomePhone").evidence,
        )

    def profile(
        self,
        table,
        column,
        data_type="varchar",
        samples=None,
        is_primary_key=False,
    ):
        return ColumnProfile(
            table=table,
            column=column,
            data_type=data_type,
            is_nullable=True,
            is_primary_key=is_primary_key,
            row_count=10,
            sample_values=samples or [],
        )


if __name__ == "__main__":
    unittest.main()
