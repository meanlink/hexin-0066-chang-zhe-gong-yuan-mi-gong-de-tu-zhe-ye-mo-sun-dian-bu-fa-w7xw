CREATE TABLE replacement_issues (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    desk_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    operator_id bigint NOT NULL REFERENCES users(id),
    page_count integer NOT NULL CHECK(page_count>0),
    state text NOT NULL DEFAULT 'held' CHECK(state IN ('held','issued')),
    dispatched_by bigint REFERENCES users(id),
    FOREIGN KEY (desk_id,edition_id) REFERENCES desk_stock(desk_id,edition_id),
    UNIQUE(id,desk_id,edition_id)
);
CREATE TABLE issue_groups (
    issue_id bigint NOT NULL REFERENCES replacement_issues(id),
    group_id bigint NOT NULL UNIQUE REFERENCES crease_groups(id),
    PRIMARY KEY(issue_id,group_id)
);
CREATE TABLE replacement_copies (
    desk_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    issue_id bigint NOT NULL,
    copy_code text NOT NULL,
    PRIMARY KEY(desk_id,edition_id,copy_code),
    FOREIGN KEY(issue_id,desk_id,edition_id) REFERENCES replacement_issues(id,desk_id,edition_id)
);
