CREATE TABLE map_editions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    fold_count integer NOT NULL CHECK(fold_count BETWEEN 1 AND 8),
    fold_length_mm double precision NOT NULL CHECK(fold_length_mm>0)
);
CREATE TABLE information_desks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    park_gate text NOT NULL
);
CREATE TABLE desk_stock (
    desk_id bigint NOT NULL REFERENCES information_desks(id),
    edition_id bigint NOT NULL REFERENCES map_editions(id),
    on_hand integer NOT NULL CHECK(on_hand>=0),
    PRIMARY KEY (desk_id,edition_id)
);
