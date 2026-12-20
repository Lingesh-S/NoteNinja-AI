# Databases: B-tree indexes

## Why indexes
- almost every index in Postgres, MySQL, SQLite is a B-tree (or close relative)
- no index -> full table scan: read every row (e.g. 50M customers, find one email)
- index = separate structure to jump straight to the rows

## Disks and pages
- data stored in fixed-size pages (4 or 8 KB)
- page = unit of I/O; reading 1 byte costs a whole page
- disk read thousands of times slower than memory
- cost of a lookup = number of page reads -> minimise page reads

## Why not a binary search tree
- balanced BST over 1M keys ~ 20 levels -> 20 page reads, too many
- fix: make each node much wider

## B-tree structure
- node = one page, many keys (hundreds)
- fanout = number of children per node; large fanout -> short tree
- fanout 100 -> 1 million keys in 6 levels (6 page reads, top level usually cached)
- keys sorted inside a node, child pointers between keys
- perfectly balanced: all leaves at the same depth

## B+ tree
- internal nodes only route; entries (key + row pointer) live in the leaves
- leaves linked left to right -> range queries: find the first leaf, walk the links, never go back up

## Search
- start at root, binary search inside the page, follow the child pointer, repeat
- cost = height of the tree in page reads

## Insert
- find the leaf; if room, insert in sorted position
- if full: split, move upper half to a new node, push the middle key up to the parent
- splits can propagate up
- root split -> new root: the only way the tree gets taller (grows at the root, not the leaves)

## Example: leaf split
- max 4 keys per leaf; leaf 10, 20, 30, 40 + insert 25 -> split
- 10, 20 stay; 25, 30, 40 go to the new leaf; copy of 25 goes up as the separator
- search 22 -> left leaf, 35 -> right leaf; a full parent splits the same way
- exam: draw the tree after a sequence of inserts

## Delete
- remove from the leaf; below half full -> borrow from a sibling, else merge
- merges can propagate
- every node except the root is at least a quarter full

## Clustered vs secondary
- clustered: table stored in index order, rows in the leaves -> can have several per table
- secondary: leaves hold pointers (often the primary key) -> second lookup for the row
- covering index: index has every column the query needs -> index-only scan, no second lookup
- e.g. index on email that includes name -> name for an email without touching the table

## Composite indexes
- order of columns matters: (last name, first name) sorted by last name first
- helps queries on last name, or last + first; not first name alone
- leftmost prefix rule (exam!)

## Cost of indexes
- every insert/update/delete updates every index -> slower writes, more disk
- unused index = pure cost

## Hash indexes
- equality lookups only, no order -> no range queries

## Next time
- query planner: when to use an index
