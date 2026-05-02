from __future__ import annotations

from app.schemas.column_profile import ColumnProfile
from app.schemas.policy import PolicyRulePack
from app.services.deterministic_signals import apply_deterministic_signals


class DemoNorthwindProfiler:
    def profile(self, policy: PolicyRulePack, sample_size: int = 5) -> list[ColumnProfile]:
        samples = [
            ColumnProfile(
                table="Employees",
                column="EmployeeID",
                data_type="integer",
                is_nullable=False,
                is_primary_key=True,
                row_count=9,
                sample_values=[1, 2, 3][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="FirstName",
                data_type="varchar",
                is_nullable=False,
                row_count=9,
                sample_values=["Nancy", "Andrew", "Janet"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="LastName",
                data_type="varchar",
                is_nullable=False,
                row_count=9,
                sample_values=["Davolio", "Fuller", "Leverling"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="HomePhone",
                data_type="varchar",
                is_nullable=True,
                row_count=9,
                sample_values=["(206) 555-9857", "(206) 555-9482"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="BirthDate",
                data_type="date",
                is_nullable=True,
                row_count=9,
                sample_values=["1948-12-08", "1952-02-19"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="Address",
                data_type="varchar",
                is_nullable=True,
                row_count=9,
                sample_values=["507 - 20th Ave. E.", "908 W. Capital Way"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="Photo",
                data_type="bytea",
                is_nullable=True,
                row_count=9,
                sample_values=["<binary photo>"][:sample_size],
            ),
            ColumnProfile(
                table="Employees",
                column="Notes",
                data_type="text",
                is_nullable=True,
                row_count=9,
                sample_values=["Education includes a BA in psychology."][:sample_size],
            ),
            ColumnProfile(
                table="Customers",
                column="CustomerID",
                data_type="varchar",
                is_nullable=False,
                is_primary_key=True,
                row_count=91,
                sample_values=["ALFKI", "ANATR"][:sample_size],
            ),
            ColumnProfile(
                table="Customers",
                column="ContactName",
                data_type="varchar",
                is_nullable=True,
                row_count=91,
                sample_values=["Maria Anders", "Ana Trujillo"][:sample_size],
            ),
            ColumnProfile(
                table="Customers",
                column="Phone",
                data_type="varchar",
                is_nullable=True,
                row_count=91,
                sample_values=["030-0074321", "(5) 555-4729"][:sample_size],
            ),
            ColumnProfile(
                table="Orders",
                column="OrderID",
                data_type="integer",
                is_nullable=False,
                is_primary_key=True,
                row_count=830,
                sample_values=[10248, 10249, 10250][:sample_size],
            ),
            ColumnProfile(
                table="Orders",
                column="ShipName",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["Vins et alcools Chevalier", "Toms Spezialitaten"][:sample_size],
            ),
            ColumnProfile(
                table="Orders",
                column="ShipAddress",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["59 rue de l'Abbaye", "Luisenstr. 48"][:sample_size],
            ),
            ColumnProfile(
                table="Products",
                column="ProductID",
                data_type="integer",
                is_nullable=False,
                is_primary_key=True,
                row_count=77,
                sample_values=[1, 2, 3][:sample_size],
            ),
            ColumnProfile(
                table="Products",
                column="ProductName",
                data_type="varchar",
                is_nullable=False,
                row_count=77,
                sample_values=["Chai", "Chang"][:sample_size],
            ),
        ]
        return apply_deterministic_signals(samples, policy)
