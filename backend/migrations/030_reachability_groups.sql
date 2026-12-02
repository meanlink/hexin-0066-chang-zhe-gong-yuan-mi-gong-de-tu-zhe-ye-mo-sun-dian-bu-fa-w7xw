CREATE TABLE crease_groups (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES fold_surveys(id),
    cluster_no integer NOT NULL CHECK(cluster_no>=0),
    span_from double precision NOT NULL,
    span_to double precision NOT NULL CHECK(span_to>=span_from),
    copy_count integer NOT NULL CHECK(copy_count>0),
    UNIQUE(survey_id,cluster_no),
    UNIQUE(id,survey_id)
);
CREATE TABLE crease_members (
    survey_id bigint NOT NULL,
    group_id bigint NOT NULL,
    point_id bigint NOT NULL UNIQUE,
    reachability double precision CHECK(reachability>=0),
    PRIMARY KEY (group_id,point_id),
    FOREIGN KEY (group_id,survey_id) REFERENCES crease_groups(id,survey_id),
    FOREIGN KEY (survey_id,point_id) REFERENCES scuffed_points(survey_id,id)
);
