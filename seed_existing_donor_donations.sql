-- Add sample donations using EXISTING donor accounts only.
-- Safe to run more than once: each donor/food-name pair is inserted only once.
-- This script does not create users, change passwords, or delete existing data.

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Vegetable Meals - Demo 01', 'Cooked Food', '25 meals',
       'Kondapur, Hyderabad', 'Freshly prepared vegetable meals for community distribution.',
       DATE_ADD(NOW(), INTERVAL 18 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor01@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Vegetable Meals - Demo 01');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Packed Rice and Dal - Demo 02', 'Cooked Food', '30 meal boxes',
       'Madhapur, Hyderabad', 'Packed rice and dal meals, prepared for same-day collection.',
       DATE_ADD(NOW(), INTERVAL 20 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor02@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Packed Rice and Dal - Demo 02');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Idli and Sambar - Demo 03', 'Breakfast', '40 plates',
       'Gachibowli, Hyderabad', 'Fresh breakfast portions packed hygienically.',
       DATE_ADD(NOW(), INTERVAL 12 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor03@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Idli and Sambar - Demo 03');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Seasonal Fresh Fruits - Demo 04', 'Fruits', '20 kg',
       'Kukatpally, Hyderabad', 'Fresh seasonal fruits suitable for distribution.',
       DATE_ADD(NOW(), INTERVAL 48 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor04@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Seasonal Fresh Fruits - Demo 04');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Bread Packets - Demo 05', 'Packaged Food', '35 packets',
       'Miyapur, Hyderabad', 'Sealed bread packets for prompt collection.',
       DATE_ADD(NOW(), INTERVAL 36 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor05@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Bread Packets - Demo 05');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Vegetable Pulao Meal Boxes - Demo 06', 'Cooked Food', '28 meal boxes',
       'Hitech City, Hyderabad', 'Freshly prepared vegetable pulao in sealed meal boxes.',
       DATE_ADD(NOW(), INTERVAL 16 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor06@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Vegetable Pulao Meal Boxes - Demo 06');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Rice and Wheat Flour - Demo 07', 'Raw Ingredients', '25 kg',
       'Manikonda, Hyderabad', 'Dry food staples stored in sealed bags.',
       DATE_ADD(NOW(), INTERVAL 72 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor07@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Rice and Wheat Flour - Demo 07');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Vegetable Curry - Demo 08', 'Cooked Food', '18 kg',
       'Nallagandla, Hyderabad', 'Fresh vegetable curry prepared for community meals.',
       DATE_ADD(NOW(), INTERVAL 10 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor08@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Vegetable Curry - Demo 08');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Milk and Yogurt Packs - Demo 09', 'Packaged Food', '24 packs',
       'Chandanagar, Hyderabad', 'Sealed dairy packs kept refrigerated.',
       DATE_ADD(NOW(), INTERVAL 24 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor09@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Milk and Yogurt Packs - Demo 09');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Chapati and Dal - Demo 10', 'Cooked Food', '32 meals',
       'Jubilee Hills, Hyderabad', 'Fresh chapatis and dal packed for distribution.',
       DATE_ADD(NOW(), INTERVAL 14 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor10@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Chapati and Dal - Demo 10');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Fresh Bananas and Apples - Demo 11', 'Fruits', '15 kg',
       'Begumpet, Hyderabad', 'Fresh fruit assortment for local distribution.',
       DATE_ADD(NOW(), INTERVAL 48 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor11@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Fresh Bananas and Apples - Demo 11');

INSERT INTO donations
    (donor_id, food_name, food_type, quantity, location, description, expiry_time, status)
SELECT u.id, 'Packed Vegetable Biryani - Demo 12', 'Cooked Food', '22 meal boxes',
       'Ameerpet, Hyderabad', 'Fresh packed vegetable biryani for same-day collection.',
       DATE_ADD(NOW(), INTERVAL 9 HOUR), 'Available'
FROM users u
WHERE u.email = 'donor12@example.com' AND u.role = 'donor'
  AND NOT EXISTS (SELECT 1 FROM donations d WHERE d.donor_id = u.id AND d.food_name = 'Packed Vegetable Biryani - Demo 12');

-- Verification: lists the newly added demo donations and their existing donor accounts.
SELECT d.id, u.email AS donor_email, u.name AS donor_name,
       d.food_name, d.quantity, d.location, d.status, d.expiry_time
FROM donations d
JOIN users u ON u.id = d.donor_id
WHERE d.food_name LIKE '%- Demo %'
ORDER BY d.id DESC;
