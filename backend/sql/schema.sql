-- Reference schema; tables are initialized by the application on first startup.

CREATE TABLE image_assets (
	id VARCHAR(32) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	filename VARCHAR(80) NOT NULL, 
	media_type VARCHAR(40) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (filename)
)

;


CREATE TABLE measurement_requests (
	id VARCHAR(32) NOT NULL, 
	image_id VARCHAR(32) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	annotations JSON NOT NULL, 
	source_id VARCHAR(32), 
	target_id VARCHAR(32), 
	nm_per_pixel FLOAT, 
	version INTEGER NOT NULL, 
	state VARCHAR(30) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(image_id) REFERENCES image_assets (id)
)

;


CREATE TABLE generation_jobs (
	id VARCHAR(32) NOT NULL, 
	request_id VARCHAR(32) NOT NULL, 
	state VARCHAR(30) NOT NULL, 
	provider VARCHAR(40) NOT NULL, 
	snapshot JSON NOT NULL, 
	code LONGTEXT, 
	code_sha256 VARCHAR(64), 
	generation_notes TEXT, 
	error TEXT, 
	lease_token VARCHAR(32), 
	lease_until DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (request_id), 
	FOREIGN KEY(request_id) REFERENCES measurement_requests (id)
)

;


CREATE TABLE reference_runs (
	id VARCHAR(32) NOT NULL, 
	request_id VARCHAR(32) NOT NULL, 
	request_version INTEGER NOT NULL, 
	result JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(request_id) REFERENCES measurement_requests (id)
)

;
