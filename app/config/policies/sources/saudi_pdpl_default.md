# Saudi PDPL Default Policy Source Brief

This source brief is the default policy input for the MVP Policy Rule Engineering Agent. It is a product-facing technical brief for privacy assessment and masking workflows, not a substitute for legal advice or a complete legal text.

## Policy Concepts

Saudi PDPL focuses on protecting personal data during collection, storage, use, disclosure, and processing. For this application, personal data means information that can identify a person directly or indirectly, including names, contact details, address and location data, personal dates, identifiers, photos or images, and free text that may contain unexpected personal details.

The MVP should treat direct identifiers and contact details as high-risk in non-production use cases. Address and location fields are also high-risk when raw values are copied to development or testing environments. Dates related to people, such as birth dates and hire dates, are medium risk because they can become quasi-identifiers. Free-text columns and photos are high risk because the content may reveal personal or sensitive information that cannot be reliably inferred from the column name alone.

## Assessment Principles

The generated technical rules should support these assessment principles:

- Data minimization: keep only the personal data needed for the selected processing purpose.
- Purpose limitation: check whether the processing purpose justifies the category of personal data.
- Proper storage: flag storage controls that cannot be verified from schema and samples alone.
- Storage limitation: avoid retaining personal data longer than needed.
- Accountability: keep a traceable record of policy interpretation, findings, remediation, and human review.

## Required Technical Categories

The agent should produce a structured technical rule pack with these categories when supported by the source and sample database context:

- direct_identifier: names and fields likely to directly identify a person, such as first name, last name, contact name, ship name, and similar recipient names.
- contact_data: phone, mobile, email, fax, and home phone values.
- address_location_data: street address, city, region, postal code, country, and shipping address fields.
- date_related_personal_data: birth date, date of birth, hire date, and similar person-related dates.
- free_text_risk: notes, descriptions, comments, remarks, and other unconstrained text fields.
- image_or_photo_data: photo, image, avatar, picture, and binary image fields.
- employee_identifier: employee IDs and internal staff identifiers.
- business_identifier: order, product, category, supplier, customer, and shipper IDs that are operational identifiers and not personal data by default in Northwind-style business data.

## Detector Expectations

The generated rule pack should include deterministic technical detectors derived from those policy concepts:

- Keyword rules for column and table names that indicate the categories above.
- Regex rules for email addresses, general phone numbers, Saudi mobile numbers, postal-code-like values, and ISO date-like values.
- Data-type and context rules where useful, especially for binary image fields, dates, and free text.

Generated regexes must be conservative enough for scanning database samples. They must compile successfully and must be associated with a data category. The app will validate generated rules before using them.

## Risk And Masking Expectations

For the development_testing purpose:

- Direct identifiers should be high risk and should use synthetic replacement or masking.
- Contact data should be high risk and should be masked or synthetically replaced.
- Address and location data should be high risk and should be generalized or masked.
- Date-related personal data should be medium risk and should be date-shifted or banded.
- Free text and image/photo data should be critical or high risk and should require redaction, removal, or human review.
- Business identifiers should be preserved unless database evidence indicates that they identify a person.
