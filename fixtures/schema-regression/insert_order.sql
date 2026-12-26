INSERT INTO demo.orders (customer_id, discount_code)
VALUES (:customer_id, :discount_code) RETURNING id
