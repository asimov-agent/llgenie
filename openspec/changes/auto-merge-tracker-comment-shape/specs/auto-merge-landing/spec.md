## MODIFIED Requirements

### Requirement: The auto-merge lane reads a tracker's comment headroom from the shape GitHub returns

The auto-merge lane MUST determine a rolling-record tracker's comment count from whatever shape
`gh` returns for `comments`, and MUST NOT raise when that value is a list of comment objects.

#### Scenario: gh returns the comment objects

- **Given** `gh issue view <tracker> --json number,comments,state` answers with `comments` as a
  list of comment objects
- **When** `tracker_comment_count` reads that tracker
- **Then** it returns the length of the list, not a raised TypeError

#### Scenario: gh returns a bare count

- **Given** a tracker read whose `comments` field is an integer
- **When** `tracker_comment_count` reads it
- **Then** it returns that integer

#### Scenario: the tracker is at the cap

- **Given** a tracker whose measured comment count is at least `COMMENT_CAP`
- **When** `record_tracker` selects where the diary can be written
- **Then** it searches for an open tracker sibling with headroom, and files one if none exists
