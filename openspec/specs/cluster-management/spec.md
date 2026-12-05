# cluster-management Specification

## Purpose
Defines the Cluster Management component: the registry of jukebox and appstor nodes, the node hardware model,
cluster usage and live-state views, discovery of OVH dedicated servers and OpenStack cloud instances, registry
synchronization with the providers, autoscaling of jukebox nodes, and manual cloud instance provisioning.

## Requirements
### Requirement: Node registry
The service SHALL treat ClusterNode records as the registered cluster nodes. A node SHALL be identified by its provider
id (`uuid`), and SHALL be addressed by hostname `{service_type}{node_ix}-{region value}`.

#### Scenario: Hostname
- **WHEN** a registered jukebox node has index 3 in region `us-west-1`
- **THEN** its hostname is `jukebox3-us-west-1`

### Requirement: Hardware model
A node's cores, memory and GPUs SHALL be derived from its flavor per the Flavors contract; dedicated flavors are
stored in lower case and modelled in upper case.

#### Scenario: Dedicated flavor
- **WHEN** a registered dedicated node has flavor `rise-3`
- **THEN** it is modelled as `RISE-3` with 8 cores, 32 GiB and one `intel-uhd-p630`

### Requirement: Node lookup
Cluster Management SHALL provide `ListNodes` (registered jukebox nodes, optionally of one region) and `GetNode` (a
registered node by id, or none when the id is not a well-formed UUID or unknown), each with its hardware model.

#### Scenario: Malformed id
- **WHEN** `GetNode("abc")` is called
- **THEN** it returns none without querying further

### Requirement: Cluster usage
`GET /jukebox/cluster/status` SHALL return, for each region with registered jukebox nodes, `usage` = number of
allocations (from `ListContainerAllocations`) on the region's nodes divided by the region's total cores, without
contacting any node.

#### Scenario: Half-used region
- **WHEN** `us-east-1` has one `l4-90` node and 11 allocations on it
- **THEN** the response contains `{"region": "us-east-1", "usage": 0.5}`

### Requirement: Live cluster state
`GET /jukebox/cluster/state` SHALL query the container engine of every registered jukebox node concurrently and
return the Cluster State contract, listing each node's running containers whose name contains `jukebox_`. Resource
statistics SHALL NOT be collected. Any engine failure SHALL fail the whole operation with `docker-api-failed`.

#### Scenario: One node down
- **WHEN** one node's container engine is unreachable
- **THEN** the response is `docker-api-failed`

### Requirement: Provider node listing
`GET /jukebox/ovh/cluster/nodes` SHALL return a list of Provider Node items combining the OVH dedicated servers and
the OpenStack cloud instances, obtained per the OVH and OpenStack contracts. Provider failures SHALL fail with
`cloud-api-failed`.

#### Scenario: Dedicated server listed
- **WHEN** OVH reports server `jukebox0-us-east-1-prod` in `us-east-vin` with commercial range `RISE-3 | Xeon`
- **THEN** it is listed with region `us-east-1`, flavor `RISE-3`, type `dedicated`, status `ACTIVE`

### Requirement: Registry synchronization
`POST /jukebox/cluster/state/sync` SHALL, for `jukebox` and then `appstor`, take the provider nodes named with that
service-type prefix and status `ACTIVE` (dedicated ones only if named `*-{APP_ENVIRONMENT}`), register those not yet
registered, unregister registered nodes of that type not among them, persist each type's changes, and return 204.

#### Scenario: Node becomes active
- **WHEN** `jukebox4-us-west-1` is `ACTIVE` and unregistered
- **THEN** it is registered with index 4, type `jukebox`, region `us-west-1`

#### Scenario: Node in error
- **WHEN** a registered cloud node reports `ERROR`
- **THEN** it is unregistered

### Requirement: Registration values
A registered node SHALL record the provider id, region, service type, node index (first decimal number in the name),
node type, lower-cased flavor and creation time (for dedicated servers, the fixed time `2026-01-01T00:00:00Z`, which
makes them preferred by placement; OQ-CLU-7).

#### Scenario: Dedicated registration
- **WHEN** dedicated server `jukebox1-us-west-1-dev` is registered in `dev`
- **THEN** it has index 1, flavor lower-case and creation time `2026-01-01T00:00:00Z`

### Requirement: Scale up
`POST /jukebox/cluster/scale` SHALL first, for each region with registered jukebox nodes, compute utilization =
allocated cores / total cores and, when it exceeds 0.95, request a new jukebox node in that region.

#### Scenario: Region full
- **WHEN** `us-east-1` has 22 of 22 cores allocated
- **THEN** a new jukebox node is requested in `us-east-1`

### Requirement: Node provisioning
A requested jukebox node SHALL NOT be created while any provider jukebox node is in `BUILD` or `BUILDING`. Otherwise
an OpenStack instance SHALL be created named `jukebox{n}-{region}` with `n` = 1 + the highest index of all provider
jukebox nodes (0 when none), flavor `l4-90`, image `debian13-jukebox-gpu-nvidia`, and the address and cloud-init for
that index.

#### Scenario: Next index
- **WHEN** the highest jukebox index is 5 and a node is requested in `us-east-1`
- **THEN** instance `jukebox6-us-east-1` with private IP `192.168.12.8` is created

### Requirement: Scale down
After scale-up, scaling SHALL delete every `ACTIVE` non-dedicated provider jukebox node at least 55 minutes old that
has no allocations (including unregistered ones), then synchronize the registry and return 204.

#### Scenario: Idle young node kept
- **WHEN** an idle cloud jukebox node is 30 minutes old
- **THEN** it is not deleted

#### Scenario: Idle old node removed
- **WHEN** an idle cloud jukebox node is 2 hours old
- **THEN** it is deleted and then unregistered by the synchronization

### Requirement: Private addressing
Private IPv4 addresses SHALL be `192.168.12.x` in `us-east-1` and `192.168.13.x` in `us-west-1`, with `x` = 2 + index
for jukebox nodes and 200 + index for appstor nodes; other regions have no address range.

#### Scenario: Appstor address
- **WHEN** appstor node 1 in `us-west-1` is addressed
- **THEN** its address is `192.168.13.201`

### Requirement: Instance provisioning
A created instance SHALL be attached to network `Ext-Net` and to network `yag-pn` with its private address, and SHALL
receive the Cloud-Init document of its service type (Contracts), base64-encoded as user data.

#### Scenario: Jukebox boot environment
- **WHEN** jukebox node 6 is created in `us-east-1`
- **THEN** its `/etc/jukebox/boot.env` contains `JUKEBOX_NODE_PRIVATE_IP=192.168.12.8` and `NODE_INDEX=6`

### Requirement: Manual instance creation
`POST /jukebox/ovh/cluster/nodes/create` with a Create Instance Request SHALL derive the index from the digits of the
name's first `-`-separated part, provision a jukebox node (`APPSTOR_NUM=1`) if the image name contains `jukebox`,
else an appstor node (`BTRFS_DEVICES=/dev/sdb`) if it contains `appstor` (case-insensitive), and return `{id}`.

#### Scenario: Appstor instance
- **WHEN** `{name: "appstor1-us-west-1", image: "debian13-appstor", region: "us-west-1", flavor: "b3-8"}` is posted
- **THEN** an instance with private IP `192.168.13.201` and appstor cloud-init is created

### Requirement: Manual creation errors
Manual creation SHALL fail with `invalid-cloud-instance-request` when the image name matches neither service type,
the name has no index, the region has no address range, or the flavor or image does not exist in the provider region.

#### Scenario: Unsupported image
- **WHEN** `{image: "ubuntu-24", name: "test1-x", ...}` is posted
- **THEN** the response is `invalid-cloud-instance-request`

### Requirement: Manual instance deletion
`POST /jukebox/ovh/cluster/nodes/{node_id}/delete` SHALL delete the OpenStack instance with that id from the first
provider region holding it and return 204, or fail with `cloud-instance-not-found`. Manual creation and deletion
SHALL NOT change the registry.

#### Scenario: Unknown instance
- **WHEN** no provider region holds instance `abc`
- **THEN** the response is `cloud-instance-not-found` with `instance_id` = `abc`

## Contracts

All contracts in this section are normative.

### Regions

| Region value | Region name | OVH dedicated region | OpenStack region | Private range |
|---|---|---|---|---|
| `us-east-1` | `US_EAST_1` | `us-east-vin` | `US-EAST-VA-1` | `192.168.12.0/24` |
| `us-west-1` | `US_WEST_1` | `us-west-hil` | `US-WEST-OR-1` | `192.168.13.0/24` |
| `eu-central-1` | `EU_CENTRAL_1` | - | - | - (OQ-CLU-3) |

### Flavors

| Flavor | Type | Cores | Memory GiB | GPUs |
|---|---|---|---|---|
| `CUSTOM-1` | dedicated | 8 | 64 | `intel-uhd-750`, `nvidia-gtx-1060` |
| `RISE-3` | dedicated | 8 | 32 | `intel-uhd-p630` |
| `SYS-3` | dedicated | 8 | 32 | `intel-uhd-p630` |
| `b2-7` | cloud | 2 | 7 | - |
| `b3-8` | cloud | 2 | 8 | - |
| `d2-2` | cloud | 1 | 2 | - |
| `d2-8` | cloud | 4 | 8 | - |
| `t2-le-45` | cloud | 15 | 45 | `nvidia-tesla-v100s` |
| `t2-le-90` | cloud | 30 | 90 | - (OQ-CLU-4) |
| `l4-90` | cloud | 22 | 90 | `nvidia-l4` |
| `l4-180` | cloud | 45 | 180 | `nvidia-l4`, `nvidia-l4` |

GPUs are listed in order; the first GPU decides the video encoder (`container-orchestration`).

### Provider Node

`{id: string, name: string, region: region value, node_type: "dedicated" | "public-cloud-instance", flavor: flavor,
status: "ACTIVE" | "BUILD" | "BUILDING" | "DELETED" | "DELETING" | "ERROR", private_ip: string | null,
public_ip: string | null, created_ts: date-time | null}`

### OVH (dedicated servers)

- Client configured with endpoint `APP_OVH_ENDPOINT` and `APP_OVH_APPLICATION_KEY`, `APP_OVH_APPLICATION_SECRET`,
  `APP_OVH_CONSUMER_KEY`.
- `GET /dedicated/server` → server names; for each, `GET /dedicated/server/{name}`; only servers with
  `iam.state = "OK"` are listed.
- Mapping: `id` = `iam.id`, `name` = `iam.displayName`, `public_ip` = `ip`, `private_ip` = null, `region` from
  `region`, `flavor` = part of `commercialRange` before `|`, trimmed; `status` = `ACTIVE`;
  `created_ts` = `2026-01-01T00:00:00+00:00`.

### OpenStack (cloud instances)

- Authentication: Keystone at `APP_OS_AUTH_URL`, identity API `APP_OS_IDENTITY_API_VERSION`, `APP_OS_USERNAME`,
  `APP_OS_PASSWORD`, project `APP_OVH_PROJECT_ID`, user domain `APP_OS_USER_DOMAIN_NAME`; one connection per
  OpenStack region in the Regions contract.
- Listing: all servers of each region; `id`, `name`, `status`, `created_ts` = `created_at`, `flavor` =
  `flavor.original_name`; IPv4 address on network `Ext-Net` → `public_ip`, IPv4 on any other network → `private_ip`;
  `node_type` = `public-cloud-instance`.
- Creation: flavor and image looked up by name, networks `Ext-Net` and `yag-pn` by name; server created with name,
  flavor, image, networks `[{Ext-Net}, {yag-pn, fixed_ip: private address}]` and base64 user data.
- Deletion: look the server up by id in each region in table order; delete it in the first region that has it.

### Cloud-Init: jukebox

```
#cloud-config
write_files:
  - path: /etc/jukebox/boot.env
    permissions: '0644'
    owner: root:root
    content: |
      JUKEBOX_NODE_PRIVATE_IP={private address}
      APPSTOR_NUM={appstor count}
      NODE_INDEX={index}
      FQDN_HOST_PREFIX=jukebox
      CLUSTER_REGION={region value}

runcmd:
  - |
    priv=$(ip -4 -o addr show | awk -v ip="{private address}" '$4~("^"ip"/"){print $2;exit}')
    gw=$(ip route show dev "$priv" | awk '/^default/{print $3;exit}')
    ip route del default dev "$priv" 2>/dev/null; ip route add default via "$gw" dev "$priv" metric 200
```

### Cloud-Init: appstor

Same structure with path `/etc/appstor/boot.env` and content lines, in order:
`APPSTOR_NODE_PRIVATE_IP={private address}`, `BTRFS_DEVICES={devices}`, `CLUSTER_REGION={region value}`,
`NODE_INDEX={index}`, `FQDN_HOST_PREFIX=appstor`; the `runcmd` section is identical.

### Cluster State (response)

`{nodes: [{id, region: region value, flavor, hw_specs: {gpus: [GPU id], cpus: integer, total_memory: integer bytes},
created_ts: date-time, cpu_usage_total: 0, memory_usage_total: 0, containers: [Live Container]}]}`

Live Container: `{id, status, created: date-time, stats: null, specs: {attrs: {cpuset_cpus: [integer], image_tag:
first image tag, memory_limit, memory_shared, name, nanocpus_limit}, env_vars: {the variables of the Environment
contract in container-orchestration, null when absent}, labels: {app_release_uuid, app_slug, user_id}}}`

### Cluster Usage (response)

`{regions: [{region: region value, usage: number}]}`

### Create Instance Request (open)

`{flavor: flavor, image: string, name: string, region: region value}` → `{id: string}`.

## Open Questions

- **OQ-CLU-1 [Architecture]**: Scale-down deletes any idle, old-enough cloud jukebox instance of the provider
  project, including instances not in the registry (manually created, or belonging to another environment if the
  project is shared) and without draining. Decide its scope.
- **OQ-CLU-2 [Product]**: Scale-up only considers regions that already have nodes (an empty region never gets a
  first node), creates at most one node while any node is building anywhere, and allocates indexes across all
  regions. Decide.
- **OQ-CLU-3 [Product]**: Region `eu-central-1` exists but has no provider mapping or address range.
- **OQ-CLU-4 [Product]**: Flavor `t2-le-90` is modelled without a GPU, unlike `t2-le-45`. Confirm.
- **OQ-CLU-5 [Product]**: Manual creation is documented as jukebox-only but also provisions appstor nodes (with a
  fixed `BTRFS_DEVICES=/dev/sdb`). Confirm.
- **OQ-CLU-6 [Architecture]**: Unknown provider flavors, statuses or regions, or a missing `Ext-Net`/`yag-pn`
  network, currently fail with `internal-server`.
- **OQ-CLU-7 [Architecture]**: Dedicated servers have no creation time; a fixed placeholder (2026-01-01) is used so
  that they are preferred by placement. Cloud nodes created before that date would sort ahead of them. Decide an
  explicit preference rule.
- **OQ-CLU-8 [Architecture]**: Synchronization unregisters nodes in any non-`ACTIVE` state (including transient
  ones), making them unavailable for placement while their containers may still run.
- **OQ-CLU-9 [Product]**: Live state fails entirely if any node is unreachable or a container lacks the expected
  labels. Decide whether partial results are acceptable.
- **OQ-CLU-10 [Product]**: Cluster usage counts allocations while scale-up counts allocated cores; they agree only
  because each container uses one core.
- **OQ-CLU-11 [Architecture]**: Isolation between environments is assumed: dedicated servers are shared and told
  apart by a `-{environment}` name suffix, cloud instances are isolated by provider project. Confirm.

## Non-Requirements

- Provider SDKs, connection caching and lookup caching are not specified.
