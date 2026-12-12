-- TiDB Cloud (MySQL 호환) 화장품 재고 관리 테이블 스키마

CREATE TABLE IF NOT EXISTS products (
    product_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_name VARCHAR(255) NOT NULL,
    stock_qty INT NOT NULL DEFAULT 0,
    CONSTRAINT chk_products_stock_qty CHECK (stock_qty >= 0)
);

CREATE TABLE IF NOT EXISTS stock_logs (
    log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id BIGINT NOT NULL,
    change_type ENUM('IN', 'OUT') NOT NULL,
    quantity INT NOT NULL,
    expiration_date DATE NOT NULL,
    log_date DATE NOT NULL,
    memo VARCHAR(255) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_stock_logs_product
        FOREIGN KEY (product_id) REFERENCES products(product_id)
        ON DELETE CASCADE,
    CONSTRAINT chk_stock_logs_quantity CHECK (quantity > 0)
);

CREATE INDEX idx_stock_logs_product_id ON stock_logs (product_id);
