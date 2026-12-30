### Changed

- **IGN's point cloud downloads faster on a fast connection** (#688): IGN takes one request a second, so parts of a file that are
  not far apart are now asked for in one, by how fast the answers come. On 5 km of road: 52 requests instead of 109, and
  about 100 s instead of 155. More is downloaded for it (204 MB instead of 115), but no more is kept on the disk.
