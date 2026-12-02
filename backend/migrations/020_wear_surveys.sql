CREATE TABLE fold_surveys (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    desk_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    folio_log text NOT NULL UNIQUE,
    fold_no integer NOT NULL CHECK(fold_no>0),
    state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','clustered')),
    noise_count integer,
    FOREIGN KEY (desk_id,edition_id) REFERENCES desk_stock(desk_id,edition_id)
);
CREATE TABLE scuffed_points (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES fold_surveys(id),
    copy_code text NOT NULL,
    along_mm double precision NOT NULL CHECK(along_mm>=0),
    offset_mm double precision NOT NULL CHECK(abs(offset_mm)<=10),
    stretch_pct double precision NOT NULL CHECK(stretch_pct BETWEEN 0 AND 40),
    is_noise boolean,
    UNIQUE(survey_id,id),
    UNIQUE(survey_id,copy_code,along_mm,offset_mm)
);
